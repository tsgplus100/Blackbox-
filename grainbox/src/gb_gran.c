/*
 * GRAINBOX on JOEBOX: Freeze for Granular pads. Original 1010music Blackbox, firmware 3.1.9.
 *
 * This file is the GRAINBOX overlay (grainbox/ in the GRAINBOX repository). It is copied into a JOEBOX source tree
 * and built with it; it edits no JOEBOX source file. Its patches are grainbox/patches/grainbox.py, applied after
 * JOEBOX's; grainbox/apply.py puts gb_dsp.c in bank 2.
 *
 *   Freeze   0..100 %, on the Granular pad's Grain page: how much of the Speed knob's playhead move is taken back
 *            each block. 100 % = the playhead stands still (Speed at 0 without touching Speed), the grains keep coming
 *            from that point; 0 % = as stock. A modulation destination: VEL KEY LFO LFO2 LFO3 ENV (the pad's slot
 *            list) and CC / EXP1..LINR (engine-wide sources, kept here through the class A pad's vtable +0x40) add to
 *            the knob, so a CC can freeze and release live. Saved in the project as "grainfreeze".
 *
 * Stability: the knob is read once a block per pad; nothing per grain; no SDRAM of its own (the state sits in the
 * unused tail of lfo.c's 0x1000-byte block, which grainbox/apply.py checks); the work is in bank 2 and without it
 * (no BBEXTRA.BIN, or another build's) Granular pads play as stock's.
 */
#include <stdint.h>
#include "gb.h"

#pragma GCC optimize("Os", "no-tree-loop-distribute-patterns")

#define FN(addr) ((addr) | 1u)
typedef int (*pad_process_fn)(uint8_t *pad, void **ctx);
typedef void (*attach_fn)(uint8_t *pad, const uint8_t *source, unsigned target, unsigned slot, float amount);
typedef void (*reset_fn)(uint8_t *obj);
typedef int (*setting_fn)(const void *store, unsigned param);
typedef void (*register_num_fn)(void *table, int param, int type, const char *label, int min, int max, const char *xml);
typedef void (*store_add_fn)(void *store, int param, int value);
#define fw_pad_process   ((pad_process_fn)FN(0x080596b0))
#define fw_attach        ((attach_fn)FN(0x0805511c))
#define fw_reset_obj     ((reset_fn)FN(0x08076080))
#define fw_setting       ((setting_fn)FN(0x08093e9c))
#define fw_register_num  ((register_num_fn)FN(0x0808c12c))
#define fw_store_add     ((store_add_fn)FN(0x08093ef6))
#define VT_A        0x080d06c8u  /* class A pad's vtable */
#define APP_PADS    (0x24020088u + 0x1840u)   /* app pad stores: + row * 0xf0 + col * 0x30 */
#define TYPE_PCT    8
#define PAD_GRANULAR 0x589

uint8_t *master_block(void);     /* master.c */
int b2_live(void);               /* cpu.c: bank 2 holds this build's payload */
void *lfo_source(const uint8_t *pad, int k);     /* lfo.c */
#define GB_OFFSET (0x56800u + 0xc00u)            /* lfo.c's block (LFO_OFFSET, 0x1000 bytes), its last 0x400 */
#define GB_MAGIC  0x47424d33u                    /* "GBM3": Freeze + the macros */
_Static_assert(sizeof(struct gb_state) <= 0x400, "gb_gran.c has the last 0x400 bytes of lfo.c's block");

struct gb_state *gb_state(void)
{
    uint8_t *mem = master_block();
    if (!mem)
        return 0;
    struct gb_state *s = (struct gb_state *)(mem + GB_OFFSET);
    if (s->magic != GB_MAGIC) {
        for (unsigned i = 0; i < sizeof *s / 4; i++)
            ((volatile uint32_t *)s)[i] = 0;
        s->magic = GB_MAGIC;
    }
    return s;
}

static unsigned pad_index(const uint8_t *pad)
{
    uint32_t id = *(const uint32_t *)(pad + 0x18);
    return ((id >> 8) & 3) * 4 + (id & 3);
}

/* The MOD page's parameter list: stock's 28 (0x080f12bc), then Freeze. */
const uint16_t gb_mod_targets[29] = {
    4, 0x62, 0x5c, 0x8f, 0x90, 0x91, 0x92, 0x4e, 0xa2, 0xc8, 0x11, 0x33, 0x32, 0x38, 0x37, 0x3a,
    0x5d, 0xb, 9, 0xa, 0x3c, 0x3e, 0x40, 0x32, 0x33, 0x38, 0x37, 0x3a,
    P_FREEZE,
};

#define PAD_VOICES  0x2c         /* voice pointers, count at +0x6c; a voice is playing while its first byte is set */
#define PAD_NVOICES 0x6c

/* Replaces bl FUN_080596b0 @0x0805bb5a: a class A pad's block. A Granular pad's voices' playheads are noted before
   it and Freeze takes back its share of their move after it (gb_dsp.c). */
int gb_pad_block(uint8_t *pad, void **ctx)
{
    struct gb_state *s;
    if (!pad[PAD_GRANULAR] || !b2_live() || (s = gb_state()) == 0)
        return fw_pad_process(pad, ctx);
    unsigned q = pad_index(pad);
    const void *store = (const void *)(APP_PADS + (q >> 2) * 0xf0u + (q & 3) * 0x30u);
    unsigned f = (unsigned)fw_setting(store, P_FREEZE);
    s->freeze[q] = (uint16_t)(f <= 1000u ? f : 0u);          /* missing (an older preset): 0, off */
    int32_t nv = *(const int32_t *)(pad + PAD_NVOICES);
    uint32_t playing = 0;
    for (int32_t i = 0; i < nv && i < 16; i++) {
        uint8_t *v = ((uint8_t **)(pad + PAD_VOICES))[i];
        if (v && *v) {
            playing |= 1u << i;
            s->head[i] = *(const int64_t *)(v + 0x10);
        }
    }
    s->playing = playing;
    int r = fw_pad_process(pad, ctx);
    if (playing)
        gb_freeze(s, pad, q, (gb_lfo_fn)lfo_source);
    return r;
}

/* ---- CC and engine-wide sources on Freeze ---- */

/* Replaces the class A pad's vtable +0x40 (FUN_0805511c @0x080d0708) */
void gb_attach(uint8_t *pad, const uint8_t *src, unsigned target, unsigned slot, float amount)
{
    struct gb_state *s;
    if (target == P_FREEZE && slot < 3 && (s = gb_state()) != 0) {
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
void gb_macro_register(void *table);   /* gb_macro.c */

/* Replaces JOEBOX's bl comp_register @0x0808d350 (the global registration's Compressor row): ours after it */
void gb_register(void *table, int param, int type, const char *label, int min, int max, const char *xml)
{
    comp_register(table, param, type, label, min, max, xml);
    fw_register_num(table, P_FREEZE, TYPE_PCT, "Freeze:", 0, 1000, "grainfreeze");
    gb_macro_register(table);
}

/* Replaces JOEBOX's bl lfo_defaults @0x0809423c and 0x080943b4 (the pad defaults' last add): ours after it */
void gb_pad_defaults(void *store, int param, int value)
{
    lfo_defaults(store, param, value);
    fw_store_add(store, P_FREEZE, 0);
}
