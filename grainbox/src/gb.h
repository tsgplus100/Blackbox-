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

#define P_SCAN      0x18a        /* Scan, "grainscan": 0..1000 per mille of the sample */

/* Stock grain knobs that are modulation destinations (K_: stock ids, not ours to check), and our targets index */
#define K_SIZE      0x17c        /* Grain Size, "grainsizeperc" */
#define K_DENSITY   0x180        /* Density, "graindensity" */
#define K_WINDOW    0x5b         /* Window, "gainssrcwin" */
#define K_PANRND    0x17f        /* Pan Rnd, "grainpanrnd" */
enum { T_FREEZE, T_SIZE, T_DENSITY, T_WINDOW, T_PANRND, T_SCAN, TARGETS };

/* A CC or engine-wide source (EXP1..LINR, MAC1..MAC4) on one of our targets: stock hands these to the pad's vtable
   +0x40, which has nothing for our ids, so gb_attach keeps them here. One list for all pads: few are ever routed. */
#define EXTS 32
struct gb_ext {
    const uint8_t *source;       /* value at +4; 0 = entry free */
    int16_t amount;              /* per mille */
    uint8_t key;                 /* pad << 3 | target (T_...) */
    uint8_t slot;                /* the MOD page's slot, 0..2 */
};
struct gb_state {
    uint32_t magic;
    uint32_t playing;            /* bit per voice: playing when the pad's block began (gb_pad_block) */
    int64_t head[16];            /* each voice's playhead then */
    uint16_t freeze[16];         /* the Freeze knob, per pad, read once a block */
    float scan[16];              /* the Scan knob, per pad, 0..1, read once a block */
    float macro[MACROS];         /* gb_macro.c: each macro's value as last written, eased toward its knob */
    int16_t mix_shown[MACROS];   /* gb_macro.c: the value each Mixer fader was last given */
    int16_t mix_rem[MACROS];     /* gb_macro.c: knob counts not yet worth a step */
    uint32_t dens_on;            /* bit per pad: its density is being moved */
    float dens_knob[16];         /* the density the knob (or a preset) set */
    float dens_wrote[16];        /* the density written here last, to tell the knob's own changes from ours */
    struct gb_ext ext[EXTS];
    uint32_t mix_dirty;          /* gb_macro.c: a Mixer fader moved, the overlay (its line) wants redrawing */
};

/* lfo.c's lfo_source, handed down by bank 1 on every call: bank 2 never branches into the cave (JOEBOX's rule,
   test_bank2.py), so a bank 2 left from another build can never call a stale address. */
typedef void *(*gb_lfo_fn)(const uint8_t *pad, int k);

/* gb_dsp.c, bank 2 */
/* after the pad's block, hold each voice's playhead back by its Freeze amount (knob + routings) */
void gb_freeze(struct gb_state *s, uint8_t *pad, unsigned q, gb_lfo_fn lfo);
/* before the pad's block: Density moved by its routings (as if its knob were turned) */
void gb_density(struct gb_state *s, uint8_t *pad, unsigned q, void *now, gb_lfo_fn lfo);
/* one grain start: Size, Window, Pan Rnd moved by their routings and the read point by Scan, for this grain only */
void gb_grain(struct gb_state *s, uint8_t *pad, void *now, uint8_t *voice, int first, int x, uint8_t *grain,
              gb_lfo_fn lfo);
/* the Mixer's overlay pass: a 2 px line across each macro fader's caption box at its macro's height */
void gb_mix_lines(const struct gb_state *s, uint8_t *view, void *canvas);

#endif
