/*
 * GRAINBOX overlay, bank 2 (leaf DSP): Freeze, Scan and the grain knobs' modulation, for Granular pads. Called by
 * gb_gran.c's hooks only when bank 2 holds this build's payload (b2_live). Original 1010music Blackbox, firmware 3.1.9.
 *
 * Freeze: a Granular pad's grains read around its voice's playhead (voice +0x10, 64-bit frames), which Speed moves
 * on. Freeze takes back that share of the block's move: 100 % = the playhead stays put (Speed at 0, whatever the Speed
 * knob says, grains keep coming from the same place), 50 % = it moves at half the speed, 0 % = as stock.
 *
 * Scan: where a grain reads, moved by 0..100 % of the sample (wrapping round it), at each grain start: with Freeze at
 * 100 % (or Speed at 0) the playhead stands still and Scan alone says where the grains read; an LFO on it sweeps them
 * through the sample.
 *
 * Modulation: stock modulates no grain knob but Speed. A grain reads the pad's settings as it starts (FUN_08057ab0):
 *   pad +0x590  size in samples (knob 0x17c: 1200 + knob * 47744, floored to a multiple of 840)
 *   pad +0x594  window, samples (knob 0x5b: 1824000 * knob^3)
 *   pad +0x59c  pan random, 0..1 (knob 0x17f)
 *   pad +0x5a0  density, 0..1 (knob 0x180); FUN_08059158 turns it into a grain count and a gap
 * gb_grain moves size, window and pan random by the sum of their routings for the grain being started, then puts the
 * pad's values back: each grain keeps what it started with. Density is per pad, once a block (gb_density), the same as
 * turning its knob. Amount 100 % = the knob's whole range. Sources: VEL KEY LFO LFO2 LFO3 ENV (the pad's slot list,
 * per voice; Density reads the pad's first playing voice) and CC / EXP1..LINR / MAC1..MAC4 (gb_state's ext list).
 * Cost: a grain with nothing routed and Scan at 0 costs one pass over the pad's (at most 8) slots and the ext list.
 */
#include <stdint.h>
#include "gb.h"

#pragma GCC optimize("Os", "no-tree-loop-distribute-patterns")

#define FN(addr) ((addr) | 1u)
typedef void (*grain_start_fn)(uint8_t *pad, void *now, uint8_t *voice, int first, int x, uint8_t *grain);
typedef void (*density_fn)(uint8_t *pad, void *now);
typedef float (*powf_fn)(float x, float y);
typedef int (*length_fn)(const void *sample);
#define fw_grain_start ((grain_start_fn)FN(0x08057ab0))   /* stock, below the cave: bank 2 may call it */
#define fw_density     ((density_fn)FN(0x08059158))
#define fw_powf        ((powf_fn)FN(0x080c7e8c))          /* the one stock turns the Window knob with */
#define fw_length      ((length_fn)FN(0x080636f0))        /* a sample's length in frames (0x10000000: not known) */

#define PAD_VOICES  0x2c         /* voice pointers, count at +0x6c; a voice is playing while its first byte is set */
#define PAD_NVOICES 0x6c
#define PAD_LIST    0x4ec        /* the pad's modulation slots, 12 bytes each, count at +0x54c, at most 8 */
#define PAD_COUNT   0x54c
#define PAD_SIZE    0x590
#define PAD_WINDOW  0x594
#define PAD_PANRND  0x59c
#define PAD_DENSITY 0x5a0
#define PAD_FIXED   0x5b5        /* byte: grains read at a fixed point (pad +0x5b8, per mille) instead of the playhead */
#define PAD_FIXEDPOS 0x5b8
#define VOICE_HEAD  0x10
#define SIZE_SPAN   47744        /* the Grain Size knob's whole range, in samples */
#define SIZE_TOP    48944
#define SIZE_STEP   840
#define WINDOW_SPAN 1824000.0f   /* the Window knob's top, before the cube */

struct entry {
    float amount;
    uint16_t target, source;
    uint8_t slot, pad[3];
};

static int tix(unsigned target)
{
    switch (target) {
    case P_FREEZE:  return T_FREEZE;
    case K_SIZE:    return T_SIZE;
    case K_DENSITY: return T_DENSITY;
    case K_WINDOW:  return T_WINDOW;
    case K_PANRND:  return T_PANRND;
    case P_SCAN:    return T_SCAN;
    default:        return -1;
    }
}

static const unsigned short target_id[TARGETS] = {P_FREEZE, K_SIZE, K_DENSITY, K_WINDOW, K_PANRND, P_SCAN};

static unsigned pad_index(const uint8_t *pad)
{
    uint32_t id = *(const uint32_t *)(pad + 0x18);
    return ((id >> 8) & 3) * 4 + (id & 3);
}

/* A slot's source, as envmod.c finds it: an object whose value is the float at +4 (0: none, or no voice for it) */
static const float *source(const uint8_t *pad, const uint8_t *voice, unsigned code, gb_lfo_fn lfo)
{
    const uint8_t *p;
    if (code == 5 || code == 6)
        p = lfo(pad, (int)code - 5);                         /* LFO2, LFO3 */
    else if (!voice)
        p = 0;
    else switch (code) {
    case 1:    p = voice + 0x4c;  break;                     /* ENV: the voice's amp envelope */
    case 4:    p = voice + 0x520; break;                     /* LFO: the voice's */
    case 0xd:  p = voice + 0x84;  break;                     /* VEL */
    case 0xe:  p = voice + 0x8c;  break;                     /* KEY */
    default:   p = 0;
    }
    return p ? (const float *)(p + 4) : 0;
}

/* Which targets (bits by T_...) have anything routed for this pad: one pass over its slots and the ext list */
static unsigned routed(const struct gb_state *s, const uint8_t *pad, unsigned q)
{
    const struct entry *e = (const struct entry *)(pad + PAD_LIST);
    uint32_t n = *(const uint32_t *)(pad + PAD_COUNT);
    unsigned bits = 0;
    for (uint32_t i = 0; i < n && i < 8; i++) {
        int t = tix(e[i].target);
        if (t >= 0)
            bits |= 1u << t;
    }
    for (int k = 0; k < EXTS; k++)
        if (s->ext[k].source && s->ext[k].key >> 3 == q)
            bits |= 1u << (s->ext[k].key & 7);
    return bits;
}

/* The sum of amount x value over everything routed to target t for this pad and voice */
static float mod_sum(const struct gb_state *s, const uint8_t *pad, unsigned q, const uint8_t *voice, int t,
                     gb_lfo_fn lfo)
{
    const struct entry *e = (const struct entry *)(pad + PAD_LIST);
    uint32_t n = *(const uint32_t *)(pad + PAD_COUNT);
    float m = 0.0f;
    for (uint32_t i = 0; i < n && i < 8; i++)
        if (e[i].target == target_id[t]) {
            const float *v = source(pad, voice, e[i].source, lfo);
            if (v)
                m += e[i].amount * *v;
        }
    unsigned key = q << 3 | (unsigned)t;
    for (int k = 0; k < EXTS; k++)
        if (s->ext[k].source && s->ext[k].key == key)
            m += (float)s->ext[k].amount * 0.001f * *(const float *)(s->ext[k].source + 4);
    return m;
}

static float clamp01(float v)
{
    return v < 0.0f ? 0.0f : v > 1.0f ? 1.0f : v;
}

/* ---- Freeze: after the pad's block ---- */

void gb_freeze(struct gb_state *s, uint8_t *pad, unsigned q, gb_lfo_fn lfo)
{
    int32_t nv = *(const int32_t *)(pad + PAD_NVOICES);
    int any = routed(s, pad, q) >> T_FREEZE & 1;
    float base = (float)s->freeze[q] * 0.001f;
    if (!any && base <= 0.0f)
        return;
    for (int32_t i = 0; i < nv && i < 16; i++) {
        uint8_t *v = ((uint8_t **)(pad + PAD_VOICES))[i];
        if (!v || !*v || !(s->playing >> i & 1))
            continue;                                /* not playing, or started in this block: as stock */
        float f = any ? base + mod_sum(s, pad, q, v, T_FREEZE, lfo) : base;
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

/* ---- Density: before the pad's block ---- */

static uint8_t *first_voice(uint8_t *pad)
{
    int32_t nv = *(const int32_t *)(pad + PAD_NVOICES);
    for (int32_t i = 0; i < nv && i < 16; i++) {
        uint8_t *v = ((uint8_t **)(pad + PAD_VOICES))[i];
        if (v && *v)
            return v;
    }
    return 0;
}

void gb_density(struct gb_state *s, uint8_t *pad, unsigned q, void *now, gb_lfo_fn lfo)
{
    uint32_t bit = 1u << q;
    float *d = (float *)(pad + PAD_DENSITY);
    int on = routed(s, pad, q) >> T_DENSITY & 1;
    if (!(s->dens_on & bit)) {
        if (!on)
            return;                                  /* the common case: nothing on Density, nothing done */
        s->dens_on |= bit;
        s->dens_knob[q] = s->dens_wrote[q] = *d;
    } else if (*d != s->dens_wrote[q]) {
        s->dens_knob[q] = *d;                        /* the knob or a preset moved it */
    }
    float want = s->dens_knob[q];
    if (on)
        want = clamp01(want + mod_sum(s, pad, q, first_voice(pad), T_DENSITY, lfo));
    else
        s->dens_on &= ~bit;                          /* routing gone: the knob's value back, once */
    float diff = want - *d;
    if (diff == 0.0f || (on && diff < 0.002f && diff > -0.002f))
        return;                                      /* a change too small to hear is not worth stock's recount */
    *d = s->dens_wrote[q] = want;
    fw_density(pad, now);
}

/* ---- every grain start ---- */

void gb_grain(struct gb_state *s, uint8_t *pad, void *now, uint8_t *voice, int first, int x, uint8_t *grain,
              gb_lfo_fn lfo)
{
    unsigned q = pad_index(pad);
    unsigned bits = routed(s, pad, q) & (1u << T_SIZE | 1u << T_WINDOW | 1u << T_PANRND | 1u << T_SCAN);
    float scan = s->scan[q];
    if (!bits && scan <= 0.0f) {
        fw_grain_start(pad, now, voice, first, x, grain);   /* nothing to move: as stock */
        return;
    }
    int32_t *size = (int32_t *)(pad + PAD_SIZE), knob = *size;
    int32_t *window = (int32_t *)(pad + PAD_WINDOW), win = *window;
    float *panrnd = (float *)(pad + PAD_PANRND), pan = *panrnd;
    int64_t *head = (int64_t *)(voice + VOICE_HEAD), playhead = *head;
    int32_t *fixed = (int32_t *)(pad + PAD_FIXEDPOS), fixpos = *fixed;
    float m;

    if (bits >> T_SCAN & 1)
        scan += mod_sum(s, pad, q, voice, T_SCAN, lfo);
    scan -= (float)(int)scan;                        /* wraps round the sample, either way */
    if (scan < 0.0f)
        scan += 1.0f;
    if (scan > 0.0f) {
        if (pad[PAD_FIXED]) {
            int32_t f = fixpos + (int32_t)(scan * 1000.0f);
            *fixed = f >= 1000 ? f - 1000 : f;
        } else {
            int32_t len = fw_length(*(void *const *)(voice + 0xc));
            if (len > 0 && len < 0x10000000) {
                int64_t h = playhead + (int32_t)(scan * (float)len);   /* len < 2^28: fits */
                *head = h >= len ? h - len : h;
            }
        }
    }
    if ((bits >> T_SIZE & 1) && (m = mod_sum(s, pad, q, voice, T_SIZE, lfo)) != 0.0f) {
        int32_t top = knob > SIZE_TOP ? knob : SIZE_TOP;    /* a synced size may be longer than the knob goes */
        int32_t z = knob + (int32_t)(m * (float)SIZE_SPAN);
        z = z > top ? top : z;
        z = z / SIZE_STEP * SIZE_STEP;
        *size = z < SIZE_STEP ? SIZE_STEP : z;
    }
    if ((bits >> T_WINDOW & 1) && (m = mod_sum(s, pad, q, voice, T_WINDOW, lfo)) != 0.0f) {
        float k = win > 0 ? fw_powf((float)win * (1.0f / WINDOW_SPAN), 1.0f / 3.0f) : 0.0f;
        k = clamp01(k + m);
        *window = (int32_t)(WINDOW_SPAN * k * k * k);
    }
    if ((bits >> T_PANRND & 1) && (m = mod_sum(s, pad, q, voice, T_PANRND, lfo)) != 0.0f)
        *panrnd = clamp01(pan + m);
    fw_grain_start(pad, now, voice, first, x, grain);
    *size = knob;
    *window = win;
    *panrnd = pan;
    *head = playhead;
    *fixed = fixpos;
}

/* ---- the Mixer's macro faders (gb_macro.c's gb_mix_draw, on the overlay pass: redrawn whole, so a line that moved
   leaves nothing behind). Each fader's caption box (stock's label at fader + 0x54: x, y, w, h at + 0x58, the GUI's y
   running up) gets a 2 px line at its macro's height: the box's bottom at 0, its top at 100 %. A fader stock has taken
   back for a pad's Level / Pan (param not the macro's) or not on screen gets none. */
typedef void (*fill_fn)(const int32_t *rect, int colour, void *canvas);
#define fw_fill ((fill_fn)FN(0x0808ea22))          /* a filled rectangle, palette colour */
#define LINE_COLOUR 5                              /* what stock draws the faders' frame and bar in */

void gb_mix_lines(const struct gb_state *s, uint8_t *view, void *canvas)
{
    static const uint16_t off[MACROS] = {0x2c48, 0x2cf4, 0x2da0, 0x2e4c};
    static const uint16_t id[MACROS] = {P_MACRO1, P_MACRO2, P_MACRO3, P_MACRO4};
    for (int k = 0; k < MACROS; k++) {
        const uint8_t *f = view + off[k];
        if (!*(void *const *)(f + 0x2c) || *(const uint16_t *)(f + 0x3e) != id[k])
            continue;
        const int32_t *box = (const int32_t *)(f + 0x58);
        int32_t w = box[2] - 6, h = box[3] - 6, v = s->mix_shown[k];
        if (w <= 0 || h <= 0 || v < 0 || v > 1000)
            continue;
        int32_t r[4] = {box[0] + 3, box[1] + 2 + h * v / 1000, w, 2};
        fw_fill(r, LINE_COLOUR, canvas);
    }
}
