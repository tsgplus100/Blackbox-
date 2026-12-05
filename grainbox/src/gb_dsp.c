/*
 * GRAINBOX overlay, bank 2 (leaf DSP): Freeze for Granular pads. Called by gb_gran.c's pad block hook only when bank 2
 * holds this build's payload (b2_live). Original 1010music Blackbox, firmware 3.1.9.
 *
 * A Granular pad's grains read around its voice's playhead (voice +0x10, 64-bit frames), which Speed moves on. Freeze
 * takes back that share of the block's move: 100 % = the playhead stays put (Speed at 0, whatever the Speed knob
 * says, grains keep coming from the same place), 50 % = it moves at half the speed, 0 % = as stock.
 */
#include <stdint.h>
#include "gb.h"

#pragma GCC optimize("Os", "no-tree-loop-distribute-patterns")

#define PAD_VOICES  0x2c         /* voice pointers, count at +0x6c; a voice is playing while its first byte is set */
#define PAD_NVOICES 0x6c
#define PAD_LIST    0x4ec        /* the pad's modulation slots, 12 bytes each, count at +0x54c, at most 8 */
#define PAD_COUNT   0x54c
#define VOICE_HEAD  0x10

struct entry {
    float amount;
    uint16_t target, source;
    uint8_t slot, pad[3];
};

/* A slot's source, as envmod.c finds it: an object whose value is the float at +4 */
static const float *source(const uint8_t *pad, const uint8_t *voice, unsigned code, gb_lfo_fn lfo)
{
    const uint8_t *p;
    switch (code) {
    case 5:
    case 6:    p = lfo(pad, (int)code - 5); break;        /* LFO2, LFO3 */
    case 1:    p = voice + 0x4c;  break;                     /* ENV: the voice's amp envelope */
    case 4:    p = voice + 0x520; break;                     /* LFO: the voice's */
    case 0xd:  p = voice + 0x84;  break;                     /* VEL */
    case 0xe:  p = voice + 0x8c;  break;                     /* KEY */
    default:   p = 0;
    }
    return p ? (const float *)(p + 4) : 0;
}

void gb_freeze(struct gb_state *s, uint8_t *pad, unsigned q, gb_lfo_fn lfo)
{
    int32_t nv = *(const int32_t *)(pad + PAD_NVOICES);
    const struct entry *e = (const struct entry *)(pad + PAD_LIST);
    uint32_t n = *(const uint32_t *)(pad + PAD_COUNT);
    float base = (float)s->freeze[q] * 0.001f;
    for (int k = 0; k < 3; k++)
        if (s->ext[q][k].source)
            base += (float)s->ext[q][k].amount * 0.001f * *(const float *)(s->ext[q][k].source + 4);
    for (int32_t i = 0; i < nv && i < 16; i++) {
        uint8_t *v = ((uint8_t **)(pad + PAD_VOICES))[i];
        if (!v || !*v || !(s->playing >> i & 1))
            continue;                                /* not playing, or started in this block: as stock */
        float f = base;
        for (uint32_t j = 0; j < n && j < 8; j++)
            if (e[j].target == P_FREEZE) {
                const float *x = source(pad, v, e[j].source, lfo);
                if (x)
                    f += e[j].amount * *x;
            }
        if (f <= 0.0f)
            continue;
        if (f > 1.0f)
            f = 1.0f;
        int64_t *head = (int64_t *)(v + VOICE_HEAD), moved = *head - s->head[i];
        if (moved == 0 || moved > FREEZE_JUMP || moved < -FREEZE_JUMP)
            continue;
        *head -= (int32_t)((float)(int32_t)moved * f);   /* |moved| <= FREEZE_JUMP: 32 bits hold it */
    }
}
