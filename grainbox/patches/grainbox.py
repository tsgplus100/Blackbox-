"""GRAINBOX overlay on JOEBOX: Freeze, Scan and grain modulation for Granular pads (src/gb_gran.c, src/gb_dsp.c) and four Macros (src/gb_macro.c).

Apply after JOEBOX's patchsets and before `cave`:
  python3 patch.py solo slice duck chord cond filter cpu od comp seqfix fx2 munchi master fault grainbox cave
Every tuple checks the bytes it replaces: stock's where JOEBOX leaves a site alone, JOEBOX's own call where it hooks
one already (then ours calls JOEBOX's first). A JOEBOX that moves any of these fails here, loudly.
"""
import os
import struct

from thumb import ROOT, bl, symbols, word

sym = symbols(os.path.join(ROOT, "out", "cave.elf"))
TARGETS = sym["gb_mod_targets"]
N_STOCK, N_OURS = 28, 34
P_FREEZE, P_SCAN = 0x192, 0x18A   # gb.h


def hook(at, was, name):
    return (at, bl(at, was), bl(at, sym[name]))


def ids(*v):
    return struct.pack(f"<{len(v)}H", *v)


PATCHES = [
    # a class A pad's block (FUN_080596b0, called from the engine @0x0805bb5a)
    hook(0x0805BB5A, 0x080596B0, "gb_pad_block"),
    # every grain start (respawn, voice start, the density update's two): Scan and the grain knobs' modulation
    *[hook(a, 0x08057AB0, "gb_grain_start") for a in (0x08057FBA, 0x08058B8A, 0x0805961E, 0x08059692)],
    # CC and engine-wide sources: the class A pad's vtable +0x40 (vtable at 0x080d06c8), and the pad's reset
    (0x080D0708, word(0x0805511D), word(sym["gb_attach"] | 1)),
    hook(0x08059E28, 0x08076080, "gb_reset"),
    # the pad screen's list of parameters that have a MOD page (FUN_080b8898, FUN_080b892c): stock's 28 + Freeze, Size, Density, Window, Pan Rnd, Scan
    (0x080B8924, word(0x080F12BC), word(TARGETS)),
    (0x080B88D6, bytes.fromhex("03f13801"), bytes.fromhex("03f1") + bytes([2 * N_OURS]) + bytes.fromhex("01")),
    (0x080B8BF8, word(0x080F12BC), word(TARGETS)),
    (0x080B896A, bytes([N_STOCK, 0x22]), bytes([N_OURS, 0x22])),
    (0x080B8980, bytes([N_STOCK, 0x22]), bytes([N_OURS, 0x22])),
    # Granular pads' Grain page (both copies of the pad pages): its six knobs, then Freeze and Scan
    *[(page + 12, ids(0, 0), ids(P_FREEZE, P_SCAN)) for page in (0x080EF5E8, 0x080EF048)],
    # registration and pad defaults, chained after JOEBOX's own hooks there
    hook(0x0808D350, sym["comp_register"], "gb_register"),
    hook(0x0809423C, sym["lfo_defaults"], "gb_pad_defaults"),
    hook(0x080943B4, sym["lfo_defaults"], "gb_pad_defaults"),
    # a cell's settings store: 96 -> 128 entries (JOEBOX 2 fills a Sample pad's to 95; Freeze makes 96, full: room for what comes next). Both places
    # that size one (FUN_08093f20, FUN_080949e4). The arrays come from the permanent allocator once per cell.
    (0x08093F26, bytes.fromhex("6021"), bytes.fromhex("8021")),
    (0x080949F0, bytes.fromhex("6021"), bytes.fromhex("8021")),
    # Macros (gb_macro.c): the engine's control tick, the FX settings list (OUT page), the delay cell's defaults
    hook(0x0804CE74, sym["duck_block"], "gb_tick"),
    hook(0x08098E72, sym["munchi_list"], "gb_list"),
    hook(0x08094494, sym["munchi_defaults_last"], "gb_dly_defaults"),
    # ... and on the Mixer screen (view vtable 0x080f0f10): the four side faders and knobs (gb_macro.c). Slot 0 is
    # JOEBOX's meter tick (meter.c), which ours calls first.
    (0x080F0F10, word(sym["meter_view_tick"] | 1), word(sym["gb_mix_tick"] | 1)),
    (0x080F0F14, word(sym["meter_view_draw"] | 1), word(sym["gb_mix_draw"] | 1)),
    (0x080F0F40, word(0x080B5A4D), word(sym["gb_mix_notify"] | 1)),
    (0x080F0F44, word(0x080B5C71), word(sym["gb_mix_msg"] | 1)),
    # ... and the modulation Source list, JOEBOX's 16 + MAC1..MAC4 (the five places duck.py points at its arrays, and
    # the three counts it made 16)
    (0x0808CCC0, word(sym["duck_source_names"]), word(sym["gb_source_names"])),
    (0x080B6964, word(sym["duck_source_names"]), word(sym["gb_source_names"])),
    (0x0809A69C, word(sym["duck_source_codes"]), word(sym["gb_source_codes"])),
    (0x080B696C, word(sym["duck_source_codes"]), word(sym["gb_source_codes"])),
    (0x080B7B00, word(sym["duck_source_codes"]), word(sym["gb_source_codes"])),
    (0x0808CB3E, bytes.fromhex("10210091"), bytes.fromhex("14210091")),   # registration count: movs r1,#16 -> #20
    (0x080B67CC, bytes.fromhex("102b"), bytes.fromhex("142b")),           # knob page loop: cmp r3,#16 -> #20
    (0x080B7994, bytes.fromhex("1020"), bytes.fromhex("1420")),           # modulation screen loop: movne r0,#16 -> #20
]
