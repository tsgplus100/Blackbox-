"""GRAINBOX overlay on JOEBOX: Freeze for Granular pads (src/gb_gran.c, src/gb_dsp.c).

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
N_STOCK, N_OURS = 28, 29
P_FREEZE = 0x192   # gb.h


def hook(at, was, name):
    return (at, bl(at, was), bl(at, sym[name]))


def ids(*v):
    return struct.pack(f"<{len(v)}H", *v)


PATCHES = [
    # a class A pad's block (FUN_080596b0, called from the engine @0x0805bb5a)
    hook(0x0805BB5A, 0x080596B0, "gb_pad_block"),
    # CC and engine-wide sources: the class A pad's vtable +0x40 (vtable at 0x080d06c8), and the pad's reset
    (0x080D0708, word(0x0805511D), word(sym["gb_attach"] | 1)),
    hook(0x08059E28, 0x08076080, "gb_reset"),
    # the pad screen's list of parameters that have a MOD page (FUN_080b8898, FUN_080b892c): stock's 28 + Freeze
    (0x080B8924, word(0x080F12BC), word(TARGETS)),
    (0x080B88D6, bytes.fromhex("03f13801"), bytes.fromhex("03f1") + bytes([2 * N_OURS]) + bytes.fromhex("01")),
    (0x080B8BF8, word(0x080F12BC), word(TARGETS)),
    (0x080B896A, bytes([N_STOCK, 0x22]), bytes([N_OURS, 0x22])),
    (0x080B8980, bytes([N_STOCK, 0x22]), bytes([N_OURS, 0x22])),
    # Granular pads' Grain page (both copies of the pad pages): its six knobs, then Freeze
    *[(page + 12, ids(0), ids(P_FREEZE)) for page in (0x080EF5E8, 0x080EF048)],
    # registration and pad defaults, chained after JOEBOX's own hooks there
    hook(0x0808D350, sym["comp_register"], "gb_register"),
    hook(0x0809423C, sym["lfo_defaults"], "gb_pad_defaults"),
    hook(0x080943B4, sym["lfo_defaults"], "gb_pad_defaults"),
    # a cell's settings store: 96 -> 128 entries (JOEBOX 2 fills a Sample pad's to 95; Freeze makes 96, full: room for what comes next). Both places
    # that size one (FUN_08093f20, FUN_080949e4). The arrays come from the permanent allocator once per cell.
    (0x08093F26, bytes.fromhex("6021"), bytes.fromhex("8021")),
    (0x080949F0, bytes.fromhex("6021"), bytes.fromhex("8021")),
]
