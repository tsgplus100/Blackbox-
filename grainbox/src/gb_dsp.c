/*
 * GRAINBOX overlay, bank 2 (leaf DSP): a grain's detune for Pitch Rnd and Pitch Mode. Called by gb_gran.c's grain
 * start hook only when bank 2 holds this build's payload (b2_live). Original 1010music Blackbox, firmware 3.1.9.
 */
#include <stdint.h>
#include "gb.h"

#pragma GCC optimize("Os", "no-tree-loop-distribute-patterns")

#define FN(addr) ((addr) | 1u)
typedef float (*powf_fn)(float x, float y);
#define fw_powf ((powf_fn)FN(0x080c7e8c))

#define PAD_LIST   0x4ec         /* the pad's modulation slots, 12 bytes each, count at +0x54c, at most 8 */
#define PAD_COUNT  0x54c
#define GRAIN_RATE 0x24          /* 1.0 = as the voice plays */
#define RATE_CAP   4.0f          /* two octaves up: GRAINBOX 03's 8x read eight times the frames */
#define SHIMMER    7

void *lfo_source(const uint8_t *pad, int k);     /* lfo.c (bank 1) */

struct entry {
    float amount;
    uint16_t target, source;
    uint8_t slot, pad[3];
};

/* Pitch Mode's sets: bit k = k semitones (0..24) is a step; the same steps downwards, but for Shimmr (up only).
   The order is GRAINBOX 01..03's: a preset stores the index. */
#define S(k) (1u << (k))
static const uint32_t pmode_steps[PMODES] = {
    0, 0x1fff, S(0) | S(12), S(0) | S(7) | S(12), S(0) | S(4) | S(7) | S(12), S(0) | S(3) | S(7) | S(12),
    S(0) | S(3) | S(5) | S(7) | S(10) | S(12), S(0) | S(12),
    S(0) | S(9) | S(12), S(0) | S(10) | S(12), S(0) | S(11) | S(12), S(0) | S(12) | S(14),
    S(0) | S(5) | S(7) | S(12), S(0) | S(7) | S(14), S(0) | S(12) | S(24), S(0) | S(7) | S(12) | S(19) | S(24),
    S(0) | S(4) | S(7) | S(11) | S(12), S(0) | S(3) | S(7) | S(10) | S(12), S(0) | S(4) | S(7) | S(12) | S(14),
    S(0) | S(7) | S(14) | S(21),
};

/* A slot's source, as envmod.c finds it: an object whose value is the float at +4 */
static const float *source(const uint8_t *pad, const uint8_t *voice, unsigned code)
{
    const uint8_t *p;
    switch (code) {
    case 5:
    case 6:    p = lfo_source(pad, (int)code - 5); break;    /* LFO2, LFO3 */
    case 1:    p = voice + 0x4c;  break;                     /* ENV: the voice's amp envelope */
    case 4:    p = voice + 0x520; break;                     /* LFO: the voice's */
    case 0xd:  p = voice + 0x84;  break;                     /* VEL */
    case 0xe:  p = voice + 0x8c;  break;                     /* KEY */
    default:   p = 0;
    }
    return p ? (const float *)(p + 4) : 0;
}

void gb_detune(struct gb_state *s, const uint8_t *pad, const uint8_t *voice, unsigned q, uint8_t *grain, int guard)
{
    /* Pitch Rnd, 0..1: the knob plus whatever is routed to it */
    float amount = (float)s->pitchrnd[q] * 0.001f;
    const struct entry *e = (const struct entry *)(pad + PAD_LIST);
    uint32_t n = *(const uint32_t *)(pad + PAD_COUNT);
    for (uint32_t i = 0; i < n && i < 8; i++)
        if (e[i].target == P_PITCHRND) {
            const float *x = source(pad, voice, e[i].source);
            if (x)
                amount += e[i].amount * *x;
        }
    for (int k = 0; k < 3; k++)
        if (s->ext[q][k].source)
            amount += (float)s->ext[q][k].amount * 0.001f * *(const float *)(s->ext[q][k].source + 4);
    if (amount <= 0.0f)
        return;
    if (amount > 1.0f)
        amount = 1.0f;

    /* how far: the set's top step at 100 %, an octave at least */
    unsigned mode = s->pmode[q] < PMODES ? s->pmode[q] : 0u;
    uint32_t steps = pmode_steps[mode];
    int top = steps ? 31 - __builtin_clz(steps) : 12;
    s->rng = s->rng * 1664525u + 1013904223u;
    float semis = (float)(int32_t)s->rng * (1.0f / 2147483648.0f) * (float)(top < 12 ? 12 : top) * amount;
    if (mode) {                                  /* snapped to the nearest step of the set */
        float a = semis < 0.0f ? -semis : semis, gap = 99.0f;
        int best = 0;
        for (int k = 0; k <= 24; k++)
            if (steps >> k & 1) {
                float d = a - (float)k;
                d = d < 0.0f ? -d : d;
                if (d < gap) {
                    gap = d;
                    best = k;
                }
            }
        semis = (float)(semis < 0.0f && mode != SHIMMER ? -best : best);
    }
    if (semis == 0.0f || (semis > 0.0f && guard))
        return;                                  /* guard: the block is late already, no grain that reads faster */
    float *rate = (float *)(grain + GRAIN_RATE), r = *rate * fw_powf(2.0f, semis * (1.0f / 12.0f));
    float cap = *rate > RATE_CAP ? *rate : RATE_CAP;   /* never below what stock itself set */
    *rate = r > cap ? cap : r;
}
