/* GRAINBOX overlay: what gb_gran.c (bank 1, the hooks) and gb_dsp.c (bank 2, the grain's detune) share. */
#ifndef GB_H
#define GB_H
#include <stdint.h>

#define P_PITCHRND  0x192
#define P_PMODE     0x193
#define PMODES      20

struct gb_ext {
    const uint8_t *source;       /* value at +4; 0 = slot empty */
    int16_t amount;              /* per mille */
    int16_t spare;
};
struct gb_state {
    uint32_t magic;
    uint32_t rng;
    uint32_t stamp[16];          /* CPU_WOKE when the knobs below were read: once a block per pad */
    uint16_t pitchrnd[16];       /* per mille */
    uint8_t pmode[16];
    struct gb_ext ext[16][3];    /* CC and engine-wide sources on Pitch Rnd */
};

/* lfo.c's lfo_source, handed down by bank 1 on every call: bank 2 never branches into the cave (JOEBOX's rule,
   test_bank2.py), so a bank 2 left from another build can never call a stale address. */
typedef void *(*gb_lfo_fn)(const uint8_t *pad, int k);

/* gb_dsp.c, bank 2: the grain's detune from Pitch Rnd (knob + routings) and Pitch Mode. `guard`: no upward detune. */
void gb_detune(struct gb_state *s, const uint8_t *pad, const uint8_t *voice, unsigned q, uint8_t *grain, int guard,
               gb_lfo_fn lfo);

#endif
