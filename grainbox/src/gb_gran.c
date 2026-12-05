/*
 * GRAINBOX on JOEBOX: Pitch Rnd and Pitch Mode for Granular pads. Original 1010music Blackbox, firmware 3.1.9.
 *
 * This file is the GRAINBOX overlay (grainbox/ in the GRAINBOX repository). It is copied into a JOEBOX source tree
 * and built with it; it edits no JOEBOX source file. Its patches are grainbox/patches/grainbox.py, applied after
 * JOEBOX's; grainbox/build.sh puts gb_dsp.c in bank 2.
 *
 *   Pitch Rnd   0..100 %: each grain plays at its own random detune, up to the set's reach either way.
 *               A modulation destination: VEL KEY LFO LFO2 LFO3 ENV (the pad's slot list) and CC / EXP1..LINR (the
 *               engine-wide sources, kept here through the class A pad's vtable +0x40) add to the knob.
 *   Pitch Mode  Free (any detune), or the detune snapped to the nearest step of a set (gb_dsp.c). Pitch Rnd reaches
 *               the set's top step at 100 % (an octave at least).
 * Saved in the project as "grainpitchrnd" / "grainpitchmode", the names GRAINBOX 01..03 used: a project or a CC
 * routing from those builds keeps its values (the preset stores parameters and modulation targets by name).
 *
 * Stability (GRAINBOX 03 overloaded with several Granular pads playing):
 *  - a grain plays at most 4x (two octaves up) whatever the set; GRAINBOX 03 allowed 8x.
 *  - load guard: when the audio block has already used GUARD_PCT of its time (JOEBOX's CPU meter, cpu.c: the block's
 *    wake-up stamp and the nominal block length, both DWT cycles), a new grain is not detuned upward.
 *  - the knobs are read once a block per pad, not per grain.
 *  - no SDRAM of its own: its state (under 0x200 bytes) sits in the unused tail of lfo.c's 0x1000-byte block, which
 *    grainbox/check.py checks is still unused on every JOEBOX it is built against.
 *  - without bank 2 (no BBEXTRA.BIN, or another build's) grains play as stock's: the detune lives up there.
 *
 * A granular pad is a class A pad with byte pad +0x589 set. Each grain is started by FUN_08057ab0 (the four calls
 * hooked).
 */
#include <stdint.h>
#include "gb.h"

#pragma GCC optimize("Os", "no-tree-loop-distribute-patterns")

#define FN(addr) ((addr) | 1u)
typedef void (*grain_start_fn)(uint8_t *pad, void *now, uint8_t *voice, int first, int x, uint8_t *grain);
typedef void (*attach_fn)(uint8_t *pad, const uint8_t *source, unsigned target, unsigned slot, float amount);
typedef void (*reset_fn)(uint8_t *obj);
typedef int (*setting_fn)(const void *store, unsigned param);
typedef void (*register_num_fn)(void *table, int param, int type, const char *label, int min, int max, const char *xml);
typedef void (*register_list_fn)(void *table, int param, const char *label, const char *const *names, int count,
                                 const char *xml);
typedef void (*store_add_fn)(void *store, int param, int value);
#define fw_grain_start   ((grain_start_fn)FN(0x08057ab0))
#define fw_attach        ((attach_fn)FN(0x0805511c))
#define fw_reset_obj     ((reset_fn)FN(0x08076080))
#define fw_setting       ((setting_fn)FN(0x08093e9c))
#define fw_register_num  ((register_num_fn)FN(0x0808c12c))
#define fw_register_list ((register_list_fn)FN(0x0808c0d8))
#define fw_store_add     ((store_add_fn)FN(0x08093ef6))
#define VT_A        0x080d06c8u  /* class A pad's vtable */
#define APP_PADS    (0x24020088u + 0x1840u)   /* app pad stores: + row * 0xf0 + col * 0x30 */
#define TYPE_PCT    8
#define PAD_GRANULAR 0x589

/* JOEBOX's CPU meter (cpu.c): its state at 0x2405ffd0, "CPU4" */
#define CPU_MAGIC   (*(volatile uint32_t *)0x2405ffd0u)
#define CPU_WOKE    (*(volatile uint32_t *)0x2405ffd4u)   /* DWT stamp of this block's start */
#define CPU_NOM     (*(volatile uint32_t *)0x2405ffdcu)   /* the nominal block, cycles; 0 until measured */
#define CPU_MAGIC_V 0x43505534u
#define DWT_CYCCNT  (*(volatile uint32_t *)0xe0001004u)
#define GUARD_PCT   70u

uint8_t *master_block(void);     /* master.c */
int b2_live(void);               /* cpu.c: bank 2 holds this build's payload */
void *lfo_source(const uint8_t *pad, int k);     /* lfo.c */
#define GB_OFFSET (0x56800u + 0xc00u)            /* lfo.c's block (LFO_OFFSET, 0x1000 bytes), its last 0x400 */
#define GB_MAGIC  0x47424731u                    /* "GBG1" */
_Static_assert(sizeof(struct gb_state) <= 0x400, "gb_gran.c has the last 0x400 bytes of lfo.c's block");

static struct gb_state *gb_state(void)
{
    uint8_t *mem = master_block();
    if (!mem)
        return 0;
    struct gb_state *s = (struct gb_state *)(mem + GB_OFFSET);
    if (s->magic != GB_MAGIC) {
        for (unsigned i = 0; i < sizeof *s / 4; i++)
            ((volatile uint32_t *)s)[i] = 0;
        s->rng = 0x9e3779b9u;
        s->magic = GB_MAGIC;
    }
    return s;
}

static unsigned pad_index(const uint8_t *pad)
{
    uint32_t id = *(const uint32_t *)(pad + 0x18);
    return ((id >> 8) & 3) * 4 + (id & 3);
}

/* The MOD page's parameter list: stock's 28 (0x080f12bc), then Pitch Rnd. */
const uint16_t gb_mod_targets[29] = {
    4, 0x62, 0x5c, 0x8f, 0x90, 0x91, 0x92, 0x4e, 0xa2, 0xc8, 0x11, 0x33, 0x32, 0x38, 0x37, 0x3a,
    0x5d, 0xb, 9, 0xa, 0x3c, 0x3e, 0x40, 0x32, 0x33, 0x38, 0x37, 0x3a,
    P_PITCHRND,
};

/* Pitch Mode's names, in GRAINBOX 01..03's order (a preset stores the index); the sets are in gb_dsp.c. */
static const char *const pmode_names[PMODES] = {
    "Free", "Semi", "Oct", "5th+Oct", "Major", "Minor", "Pent", "Shimmr",
    "6th+Oct", "m7+Oct", "M7+Oct", "9th+Oct", "4th+5th", "5th+9th", "2 Oct", "2Oct+5", "Maj7", "Min7", "Add9", "5ths",
};

/* Replaces bl FUN_08057ab0 @0x08057fba, 0x08058b8a, 0x0805961e, 0x08059692: every grain start. */
void gb_grain_start(uint8_t *pad, void *now, uint8_t *voice, int first, int x, uint8_t *grain)
{
    fw_grain_start(pad, now, voice, first, x, grain);
    struct gb_state *s;
    if (!pad[PAD_GRANULAR] || !b2_live() || (s = gb_state()) == 0)
        return;
    unsigned q = pad_index(pad);
    uint32_t woke = CPU_WOKE, nom = CPU_NOM;
    if (s->stamp[q] != woke || !woke) {          /* the knobs, once a block per pad */
        const void *store = (const void *)(APP_PADS + (q >> 2) * 0xf0u + (q & 3) * 0x30u);
        unsigned r = (unsigned)fw_setting(store, P_PITCHRND), m = (unsigned)fw_setting(store, P_PMODE);
        s->pitchrnd[q] = (uint16_t)(r <= 1000u ? r : 0u);    /* missing (an older preset): 0, off */
        s->pmode[q] = (uint8_t)(m < PMODES ? m : 0u);
        s->stamp[q] = woke;
    }
    int guard = CPU_MAGIC == CPU_MAGIC_V && nom && DWT_CYCCNT - woke > nom / 100u * GUARD_PCT;
    gb_detune(s, pad, voice, q, grain, guard, (gb_lfo_fn)lfo_source);
}

/* ---- CC and engine-wide sources on Pitch Rnd ---- */

/* Replaces the class A pad's vtable +0x40 (FUN_0805511c @0x080d0708) */
void gb_attach(uint8_t *pad, const uint8_t *src, unsigned target, unsigned slot, float amount)
{
    struct gb_state *s;
    if (target == P_PITCHRND && slot < 3 && (s = gb_state()) != 0) {
        struct gb_ext *x = &s->ext[pad_index(pad)][slot];
        x->source = src;
        x->amount = (int16_t)(amount * 1000.0f + (amount < 0.0f ? -0.5f : 0.5f));
    }
    fw_attach(pad, src, target, slot, amount);
}

/* Replaces bl FUN_08076080 @0x08059e28, in the class A pad's reset (cmd 0x40, a preset load): pad +0x2f4 */
void gb_reset(uint8_t *obj)
{
    const uint8_t *pad = obj - 0x2f4;
    struct gb_state *s;
    if (*(const uint32_t *)pad == VT_A && (s = gb_state()) != 0)
        for (int k = 0; k < 3; k++)
            s->ext[pad_index(pad)][k].source = 0;
    fw_reset_obj(obj);
}

/* ---- registration and defaults ---- */

void comp_register(void *table, int param, int type, const char *label, int min, int max, const char *xml);
void lfo_defaults(void *store, int param, int value);

/* Replaces JOEBOX's bl comp_register @0x0808d350 (the global registration's Compressor row): ours after it */
void gb_register(void *table, int param, int type, const char *label, int min, int max, const char *xml)
{
    comp_register(table, param, type, label, min, max, xml);
    fw_register_num(table, P_PITCHRND, TYPE_PCT, "Pitch Rnd:", 0, 1000, "grainpitchrnd");
    fw_register_list(table, P_PMODE, "Pitch Mode:", pmode_names, PMODES, "grainpitchmode");
}

/* Replaces JOEBOX's bl lfo_defaults @0x0809423c and 0x080943b4 (the pad defaults' last add): ours after it */
void gb_pad_defaults(void *store, int param, int value)
{
    lfo_defaults(store, param, value);
    fw_store_add(store, P_PITCHRND, 0);
    fw_store_add(store, P_PMODE, 0);
}
