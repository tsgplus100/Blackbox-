/*
 * GRAINBOX overlay: four Macros. Original 1010music Blackbox, firmware 3.1.9.
 *
 *   Where:  FX menu > DLY > the OUT tab (JOEBOX's FX OUT page: Level, Low Cut, Output), then Macro 1..4, 0..100 %.
 *           Kept in the delay cell's store, saved with the project as "macro1".."macro4".
 *   Use:    MAC1..MAC4 in the modulation Source list of any pad's MOD page (and anywhere else that list is offered).
 *           Each routing has its own Amount (negative included), so one macro moves any number of parameters on any
 *           number of pads at once.
 *   How:    the engine has ten global modulation sources (mod1..mod10, the CV inputs of the Eurorack sibling) that the
 *           Blackbox never feeds; JOEBOX's duck shapes use mod1..mod4. The macros are mod5..mod8 (source codes 0x13..
 *           0x16, the engine's dispatcher FUN_080519e0): once a block their value is the knob's, eased over ~20 ms so
 *           a turn never steps. Routing, per-slot amount and preset save / load of the routings are stock's.
 *
 * Hooks, each chained after JOEBOX's own at the same site: the engine's control tick (duck_block), the FX settings
 * list (munchi_list: the OUT page gets the four knobs), the delay cell's defaults (munchi_defaults_last), and the
 * Source list (JOEBOX's 16 entries + MAC1..MAC4: test_grainbox.py checks the first 16 against JOEBOX's own).
 */
#include <stdint.h>
#include "gb.h"

#pragma GCC optimize("Os", "no-tree-loop-distribute-patterns")

#define FN(addr) ((addr) | 1u)
typedef int (*setting_fn)(const void *store, unsigned param);
typedef void (*register_num_fn)(void *table, int param, int type, const char *label, int min, int max, const char *xml);
typedef void (*store_add_fn)(void *store, int param, int value);
typedef void (*list_add_fn)(void *list, int param, int value);
typedef int (*cell_type_fn)(const void *store);
#define fw_setting       ((setting_fn)FN(0x08093e9c))
#define fw_register_num  ((register_num_fn)FN(0x0808c12c))
#define fw_store_add     ((store_add_fn)FN(0x08093ef6))
#define fw_list_add      ((list_add_fn)FN(0x080a5038))
#define APP_FX       (0x24020088u + 0x2fc0u)    /* app: FX cell records (each its settings store), row 0 the delay */
#define CELL_DELAY   0x26
#define TYPE_PCT     8
#define P_OUT_LEVEL  0x149           /* JOEBOX's FX OUT page (fxout.c): Level, Low Cut, Output */
#define P_OUT_CUT    0x14a
#define P_OUT_DEST   0x148
#define EASE         0.25f           /* per block (5.3 ms): ~20 ms to settle */
typedef void (*set_fn)(void *store, int param, int value);
#define fw_set           ((set_fn)FN(0x08093ecc))
#define SETTINGS     ((void *)(0x24020088u + 0x8c90u))   /* app: global settings store */
#define CELL_REVERB  0x4b
#define P_COMP       0xb4            /* Compressor: Off, Stock, Glue .. Limit (7 = Smash, gone) */
#define COMP_SMASH   7
#define P_FX2_TYPE   0x198           /* the reverb's Type: Plate (1 = Room, gone) */

/* the value float of each source object: engine + the dispatcher's offset + 4 (codes 0x13, 0x14, 0x15, 0x16) */
static const uint16_t value_off[MACROS] = {0xd71c, 0xd6b8, 0xd654, 0xd5f0};
static const uint16_t macro_id[MACROS] = {P_MACRO1, P_MACRO2, P_MACRO3, P_MACRO4};

struct gb_state *gb_state(void);         /* gb_gran.c */
int duck_block(uint8_t *engine, void *a, void *b);
void munchi_list(void *list, void *store);
void munchi_defaults_last(void *store, int param, int value);

/* Replaces JOEBOX's bl duck_block @0x0804ce74 (the engine's control tick, once a block): the macros, then JOEBOX's */
int gb_tick(uint8_t *engine, void *a, void *b)
{
    struct gb_state *s = gb_state();
    if (s)
        for (int k = 0; k < MACROS; k++) {
            int v = fw_setting((const void *)APP_FX, macro_id[k]);
            float want = (v > 0 && v <= 1000) ? (float)v * 0.001f : 0.0f;   /* missing (an older project): 0 */
            float m = s->macro[k];
            m += (want - m) * EASE;
            if (m - want < 0.0005f && want - m < 0.0005f)
                m = want;
            s->macro[k] = m;
            *(float *)(engine + value_off[k]) = m;
        }
#ifndef GB_KEEP_SMASH_ROOM
    /* Smash and Room are left out (apply.py): a setting or project saved with either goes back to Stock / Plate, so
       the screen shows what plays (it plays that already: comp.c and fx2.c treat both as gone) */
    if (fw_setting(SETTINGS, P_COMP) == COMP_SMASH)
        fw_set(SETTINGS, P_COMP, 1);
    for (unsigned row = 0; row < 5; row++) {
        void *store = (void *)(APP_FX + row * 0x18u);
        if (*(void **)store && (*(cell_type_fn *)*(void **)store)(store) == CELL_REVERB
            && fw_setting(store, P_FX2_TYPE) != 0)
            fw_set(store, P_FX2_TYPE, 0);
    }
#endif
    return duck_block(engine, a, b);
}

/* Replaces JOEBOX's bl munchi_list @0x08098e72 (an FX cell's settings list, built for the knob screen). When it is
   the delay's OUT page (JOEBOX's three and nothing else), the four macros follow. */
void gb_list(void *list, void *store)
{
    munchi_list(list, store);
    const uint8_t *l = (const uint8_t *)list;
    if (*(const uint32_t *)l != 3u || (*(cell_type_fn *)*(void *const *)store)(store) != CELL_DELAY)
        return;
    if (*(const uint16_t *)(l + 4) != P_OUT_LEVEL || *(const uint16_t *)(l + 16) != P_OUT_CUT
        || *(const uint16_t *)(l + 28) != P_OUT_DEST)
        return;
    for (int k = 0; k < MACROS; k++)
        fw_list_add(list, macro_id[k], fw_setting(store, macro_id[k]));
}

/* Replaces JOEBOX's bl munchi_defaults_last @0x08094494 (the delay cell's defaults, last add): ours after it */
void gb_dly_defaults(void *store, int param, int value)
{
    munchi_defaults_last(store, param, value);
    for (int k = 0; k < MACROS; k++)
        fw_store_add(store, macro_id[k], 0);
}

void gb_macro_register(void *table)
{
    static const char *const label[MACROS] = {"Macro 1:", "Macro 2:", "Macro 3:", "Macro 4:"};
    static const char *const xml[MACROS] = {"macro1", "macro2", "macro3", "macro4"};
    for (int k = 0; k < MACROS; k++)
        fw_register_num(table, macro_id[k], TYPE_PCT, label[k], 0, 1000, xml[k]);
}

/* The pad modulation Source list (param 0x53): JOEBOX's sixteen (duck.c's duck_source_names / _codes, copied: a
   C initializer cannot read another array), then the macros. */
const char *const gb_source_names[20] = {
    (const char *)0x080cea68, /* none */ (const char *)0x080cea94, /* VEL  */
    "KEY",
    (const char *)0x080ce644, /* LFO  */ "LFO2", "LFO3",
    (const char *)0x080cea70, /* PTCH */
    (const char *)0x080cea78, /* MODW */ (const char *)0x080cea80, /* MVOL */
    (const char *)0x080cea88, /* MPAN */ (const char *)0x080cea90, /* CC   */
    "ENV",
    "EXP1", "EXP2", "PUMP", "LINR",
    "MAC1", "MAC2", "MAC3", "MAC4",
};
const uint16_t gb_source_codes[20] = {
    0, 0xd, 0xe, 4, 5, 6, 0x19, 0x1a, 0x1c, 0x1d, 0x8000,
    1,
    0x12, 0x11, 0x10, 0xf,
    0x13, 0x14, 0x15, 0x16,                      /* mod5..mod8 */
};
