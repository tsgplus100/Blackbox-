/* GRAINBOX overlay: what gb_gran.c (bank 1, the hooks) and gb_dsp.c (bank 2, the DSP side) share. */
#ifndef GB_H
#define GB_H
#include <stdint.h>

#define P_FREEZE    0x192        /* Freeze, "grainfreeze": 0..1000 per mille */
#define P_MACRO1    0x193        /* Macro 1..4, "macro1".."macro4": 0..1000 per mille, in the delay cell's store */
#define P_MACRO2    0x195
#define P_MACRO3    0x196
#define P_MACRO4    0x13d
#define MACROS      4
#define FREEZE_JUMP 16384        /* frames: a playhead that moved further than this in one block jumped (loop, a new
                                    note on the voice): left where it landed */

struct gb_ext {
    const uint8_t *source;       /* value at +4; 0 = slot empty */
    int16_t amount;              /* per mille */
    int16_t spare;
};
struct gb_state {
    uint32_t magic;
    uint32_t playing;            /* bit per voice: playing when the pad's block began (gb_pad_block) */
    int64_t head[16];            /* each voice's playhead then */
    uint16_t freeze[16];         /* the Freeze knob, per pad, read once a block */
    struct gb_ext ext[16][3];    /* CC and engine-wide sources on Freeze */
    float macro[MACROS];         /* gb_macro.c: each macro's value as last written, eased toward its knob */
};

/* lfo.c's lfo_source, handed down by bank 1 on every call: bank 2 never branches into the cave (JOEBOX's rule,
   test_bank2.py), so a bank 2 left from another build can never call a stale address. */
typedef void *(*gb_lfo_fn)(const uint8_t *pad, int k);

/* gb_dsp.c, bank 2: after the pad's block, hold each voice's playhead back by its Freeze amount (knob + routings) */
void gb_freeze(struct gb_state *s, uint8_t *pad, unsigned q, gb_lfo_fn lfo);

#endif
