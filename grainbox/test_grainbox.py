"""GRAINBOX overlay: Freeze (src/gb_gran.c, src/gb_dsp.c) under Unicorn, on the JOEBOX tree it was built into.

Run from that tree (grainbox/build.sh copies it there and runs it). Real code runs for: the registration chain
(JOEBOX's comp_register, then ours), the pad defaults chain (JOEBOX's lfo_defaults, then ours), the pad block hook
and the bank 2 freeze, the settings lookup (FUN_08093e9c) over a pad store built here, the CC attach and the reset.
Stubbed: stock's registrars and store add (recorded), the pad's block itself (FUN_080596b0: moves each playing
voice's playhead as Speed would, by what the test says), stock's attach and reset, b2_live, lfo_source.
NOT checked: the knobs on the glass, the sound, a whole preset save / load (JOEBOX's test_savexml, run by build.sh
on this image, covers the store and the writer).
"""
import glob
import struct
import sys

from unicorn.arm_const import UC_ARM_REG_SP

from emu import BASE, Emu

IMG = glob.glob("out/*+grainbox+cave/BLACKBOX.bin")[0]
e = Emu(IMG, "out/cave.elf")
img = open(IMG, "rb").read()
stock = open("firmware/BLACKBOX-3.1.9.bin", "rb").read()
fails = 0
P_FREEZE = 0x192


def check(label, cond, detail=""):
    global fails
    print(("PASS " if cond else "FAIL ") + label + (f"  [{detail}]" if not cond else ""))
    fails += not cond


def sp(k):
    return e.r32(e.uc.reg_read(UC_ARM_REG_SP) + 4 * k)


e.uc.mem_map(0x38800000, 0x1000)
e.uc.mem_map(0x58024000, 0x1000)
e.uc.mem_map(0xC0000000, 0x90000)
e.w32(0x38800F70, 0xC0000000)
e.w32(0x38800F74, 0xC0000000 ^ 0x5052534D)
STATE = 0xC0000000 + 0x56800 + 0xC00

# ---- registration: JOEBOX's whole global chain (comp_register), then ours, each id once
regs = []
lists = []   # (param, count, names) of each list registered


def reg_list():
    regs.append((e.arg(1), e.cstr(e.arg(2)), None, e.cstr(sp(1))))
    lists.append((e.arg(1), sp(0), [e.cstr(e.r32(e.arg(3) + 4 * i)) for i in range(min(sp(0), 16))]))


e.stub(0x0808C0D8, reg_list)
e.stub(0x0808C12C, lambda: regs.append((e.arg(1), e.cstr(e.arg(3)), (sp(0), sp(1)), e.cstr(sp(2)))))
e.stub(0x0808C102, lambda: regs.append((e.arg(1), "", None, "")))
TEXT = 0x24070000
e.uc.mem_write(TEXT, b"Compressor:\0\0\0\0\0comp\0")
from emu import STACK
e.uc.mem_write(STACK, struct.pack("<III", 0, 1, TEXT + 16))   # min, max, xml: the three stack arguments
e.call("gb_register", 0x24001000, 0xB4, 0, TEXT)
ids = [r[0] for r in regs]
check("JOEBOX's registration chain runs first (Compressor 0xb4 and the rest of comp_register's)", ids[0] == 0xB4 and len(ids) > 10, ids[:4])
check("then Freeze 0..100 % as \"grainfreeze\"", regs[-5] == (P_FREEZE, "Freeze:", (0, 1000), "grainfreeze"), regs[-5])
MACRO_IDS = [0x193, 0x195, 0x196, 0x13D]
check("then Macro 1..4, 0..100 %, saved as macro1..macro4",
      regs[-4:] == [(MACRO_IDS[k], f"Macro {k + 1}:", (0, 1000), f"macro{k + 1}") for k in range(4)], regs[-4:])
check("no id is registered twice in that chain (ours collides with none of JOEBOX's)", len(ids) == len(set(ids)),
      sorted({i for i in ids if ids.count(i) > 1}))
check("Pitch Rnd / Pitch Mode (GRAINBOX 04) are gone", not any(r[3] in ("grainpitchrnd", "grainpitchmode") for r in regs))

# ---- pad defaults: JOEBOX's last add, its LFO defaults, then ours
added = []
e.stub(0x08093EF6, lambda: added.append((e.arg(1), e.arg(2))))
e.call("gb_pad_defaults", 0x24073000, 0xDC, 0)
check("pad defaults: JOEBOX's chain first, then Freeze 0", added[0] == (0xDC, 0) and added[-1] == (P_FREEZE, 0) and added[-2][0] != P_FREEZE, added[-3:])
for site in (0x08093F26, 0x080949F0):
    check(f"a cell's settings store holds 128 entries @{site:#x}", img[site - BASE:site - BASE + 2] == bytes.fromhex("8021"))
for page in (0x080EF5E8, 0x080EF048):
    w = list(struct.unpack("<8H", img[page - BASE:page - BASE + 16]))
    check(f"Granular Grain page @{page:#x}: its six knobs, then Freeze, then the empty eighth",
          w[:6] == list(struct.unpack("<6H", stock[page - BASE:page - BASE + 12])) and w[6:] == [P_FREEZE, 0], w)
for site in (0x08057FBA, 0x08058B8A, 0x0805961E, 0x08059692):
    check(f"the grain start @{site:#x} is JOEBOX's / stock's again (GRAINBOX 04's hook gone)", img[site - BASE:site - BASE + 4] == stock[site - BASE:site - BASE + 4])

# ---- the pad's block
e = Emu(IMG, "out/cave.elf")
e.uc.mem_map(0x38800000, 0x1000)
e.uc.mem_map(0x58024000, 0x1000)
e.uc.mem_map(0xC0000000, 0x90000)
e.w32(0x38800F70, 0xC0000000)
e.w32(0x38800F74, 0xC0000000 ^ 0x5052534D)
PAD, VOICES, ARR, SRC = 0x24030000, 0x24034000, 0x24072000, 0x24036000
live = [1]
move = {}                                           # voice index -> frames the block moves its playhead
started = []                                        # voices the block starts (not playing before it)


def block():
    for i, d in move.items():
        v = VOICES + 0x600 * i
        e.uc.mem_write(v + 0x10, struct.pack("<q", struct.unpack("<q", e.uc.mem_read(v + 0x10, 8))[0] + d))
    for i in started:
        e.uc.mem_write(VOICES + 0x600 * i, b"\x01")
    e.ret(0x55)


e.stub(0x080596B0, block)
e.stub(e.sym["b2_live"], lambda: e.ret(live[0]))
e.stub(e.sym["lfo_source"], lambda: e.ret(SRC))
STORE0 = 0x24020088 + 0x1840


def store(entries):
    e.uc.mem_write(ARR, b"".join(struct.pack("<HHI", k, 0, v & 0xFFFFFFFF) for k, v in entries))
    e.w32(STORE0 + 4, ARR)
    e.uc.mem_write(STORE0 + 10, struct.pack("<H", len(entries)))


def pad(granular=1, slots=(), voices=4, playing=(0, 1, 2, 3)):
    e.uc.mem_write(PAD, bytes(0x600))
    e.uc.mem_write(PAD + 0x589, bytes([granular]))
    for i, (amount, target, source) in enumerate(slots):
        e.uc.mem_write(PAD + 0x4EC + 12 * i, struct.pack("<fHHB3x", amount, target, source, 0))
    e.w32(PAD + 0x54C, len(slots))
    e.w32(PAD + 0x6C, voices)
    for i in range(voices):
        v = VOICES + 0x600 * i
        e.uc.mem_write(v, bytes(0x600))
        e.uc.mem_write(v, bytes([1 if i in playing else 0]))
        e.uc.mem_write(v + 0x10, struct.pack("<q", 100000 + 1000 * i))
        e.w32(PAD + 0x2C + 4 * i, v)


def heads(voices=4):
    return [struct.unpack("<q", e.uc.mem_read(VOICES + 0x600 * i + 0x10, 8))[0] - 100000 - 1000 * i for i in range(voices)]


def run(n=1):
    for _ in range(n):
        r = e.call("gb_pad_block", PAD, 0)
    return heads()


move.update({0: 256, 1: 128, 2: -256, 3: 256})
pad(); store([(0x9C, 1)])
check("a project from before Freeze (no entry): the playheads move as Speed says", run(3) == [768, 384, -768, 768], heads())
check("...and the pad's block result is passed back", e.uc.reg_read(__import__("unicorn").arm_const.UC_ARM_REG_R0) == 0x55)
pad(); store([(P_FREEZE, 1000)])
check("Freeze 100 %: every playhead stands still, forwards or backwards", run(5) == [0, 0, 0, 0], heads())
pad(); store([(P_FREEZE, 500)])
check("Freeze 50 %: half the move", run(4) == [512, 256, -512, 512], heads())
pad(); store([(P_FREEZE, 0)])
check("Freeze 0 %: as stock", run(2) == [512, 256, -512, 512], heads())
move[3] = 50000
pad(); store([(P_FREEZE, 1000)])
check("a playhead that jumped (loop, a new note) is left where it landed", run(1) == [0, 0, 0, 50000], heads())
move[3] = 256
pad(playing=(0, 1)); started[:] = [2, 3]; store([(P_FREEZE, 1000)])
r = run(1)
check("voices that start during the block are left alone that block", r == [0, 0, -256, 256], r)
started.clear()
pad(granular=0); store([(P_FREEZE, 1000)])
check("a Sample pad that is not Granular: untouched", run(2) == [512, 256, -512, 512], heads())
live[0] = 0
pad(); store([(P_FREEZE, 1000)])
check("bank 2 missing or another build's: as stock", run(2) == [512, 256, -512, 512], heads())
live[0] = 1

# modulation: LFO2 at its peak on Freeze with the knob at 0; then a CC through the attach; a preset load forgets it
store([(P_FREEZE, 0)])
e.uc.mem_write(SRC + 4, struct.pack("<f", 1.0))
pad(slots=[(1.0, P_FREEZE, 5)])
check("LFO2 routed to Freeze (at its peak, amount 100 %), knob at 0: frozen", run(3) == [0, 0, 0, 0], heads())
e.uc.mem_write(SRC + 4, struct.pack("<f", 0.25))
pad(slots=[(1.0, P_FREEZE, 5)])
check("...LFO2 at 0.25: three quarters of the move", run(4) == [768, 384, -768, 768], heads())
pad()
e.uc.mem_write(SRC + 4, struct.pack("<f", 1.0))
e.stub(0x0805511C)
from unicorn.arm_const import UC_ARM_REG_S0
e.uc.reg_write(UC_ARM_REG_S0, struct.unpack("<I", struct.pack("<f", 1.0))[0])
e.call("gb_attach", PAD, SRC, P_FREEZE, 1)
check("a CC slot on Freeze (through the class A pad's attach), CC at max: frozen", run(3) == [0, 0, 0, 0], heads())
e.uc.mem_write(SRC + 4, struct.pack("<f", 0.0))
pad()
check("...CC at 0: as stock", run(1) == [256, 128, -256, 256], heads())
e.uc.mem_write(SRC + 4, struct.pack("<f", 1.0))
e.w32(PAD, 0x080D06C8)
e.stub(0x08076080)
e.call("gb_reset", PAD + 0x2F4)
pad()
check("...and a preset load (the pad's reset) forgets it", run(1) == [256, 128, -256, 256], heads())

check("state in lfo.c's block tail (master block + 0x56800 + 0xc00)", e.r32(STATE) == 0x47424D33, hex(e.r32(STATE)))

# ---- Macros (gb_macro.c)
def words16(a, n):
    return list(struct.unpack(f"<{n}H", e.uc.mem_read(a, 2 * n)))


def words32(a, n):
    return list(struct.unpack(f"<{n}I", e.uc.mem_read(a, 4 * n)))


check("Source list: JOEBOX's sixteen names exactly as duck.c has them, then MAC1..MAC4",
      words32(e.sym["gb_source_names"], 16) == words32(e.sym["duck_source_names"], 16)
      or [e.cstr(x) for x in words32(e.sym["gb_source_names"], 16)] == [e.cstr(x) for x in words32(e.sym["duck_source_names"], 16)])
check("...names 17..20 read MAC1..MAC4", [e.cstr(x) for x in words32(e.sym["gb_source_names"] + 64, 4)] == ["MAC1", "MAC2", "MAC3", "MAC4"])
check("Source codes: JOEBOX's sixteen, then 0x13..0x16 (mod5..mod8)",
      words16(e.sym["gb_source_codes"], 16) == words16(e.sym["duck_source_codes"], 16) and words16(e.sym["gb_source_codes"] + 32, 4) == [0x13, 0x14, 0x15, 0x16])
check("stock knows mod5..mod8 by name, next to mod1..mod4 (JOEBOX's duck shapes): the preset saves and loads them",
      all(b"mod%d\0" % k in stock for k in range(1, 11)))
OFFS = {0x13: 0xD718, 0x14: 0xD6B4, 0x15: 0xD650, 0x16: 0xD5EC}
DISPATCH = {0x13: 0x08051A68, 0x14: 0x08051A72, 0x15: 0x08051A7C, 0x16: 0x08051A16}
def movw_r1(a):
    lo, hi = struct.unpack("<HH", img[a - BASE:a - BASE + 4])
    if lo & 0xFBF0 == 0xF240:
        return ((lo & 0xF) << 12) | ((lo >> 10 & 1) << 11) | ((hi >> 12 & 7) << 8) | (hi & 0xFF)
    if (lo, hi) == (0xF44F, 0x4156):
        return 0xD600
    return None
check("the engine's dispatcher (FUN_080519e0) attaches codes 0x13..0x16 to the source objects the macros write",
      all(movw_r1(DISPATCH[c]) == OFFS[c] for c in OFFS), {hex(c): hex(movw_r1(DISPATCH[c]) or 0) for c in OFFS})
for site, n in ((0x0808CB3E, "14210091"), (0x080B67CC, "142b"), (0x080B7994, "1420")):
    check(f"the Source list is twenty long @{site:#x}", img[site - BASE:site - BASE + len(n) // 2] == bytes.fromhex(n))

ENGINE = 0x24040000
e.uc.mem_write(ENGINE, bytes(0xE000))
DLY = 0x24020088 + 0x2FC0
ARR2 = 0x24074000
ticks = []
e.stub(e.sym["duck_block"], lambda: (ticks.append(e.arg(0)), e.ret(0x77)))


def dstore(entries):
    e.uc.mem_write(ARR2, b"".join(struct.pack("<HHI", k, 0, v) for k, v in entries))
    e.w32(DLY + 4, ARR2)
    e.uc.mem_write(DLY + 10, struct.pack("<H", len(entries)))


def mvals():
    return [round(struct.unpack("<f", e.uc.mem_read(ENGINE + o + 4, 4))[0], 4) for o in (0xD718, 0xD6B4, 0xD650, 0xD5EC)]


dstore([(0x38, 5)])
r = e.call("gb_tick", ENGINE, 0, 0)
check("a project from before the macros: all four 0, and JOEBOX's tick still runs (its result passed back)",
      mvals() == [0, 0, 0, 0] and ticks == [ENGINE] and e.uc.reg_read(__import__("unicorn").arm_const.UC_ARM_REG_R0) == 0x77, mvals())
dstore([(MACRO_IDS[0], 1000), (MACRO_IDS[1], 500), (MACRO_IDS[2], 0), (MACRO_IDS[3], 250)])
e.call("gb_tick", ENGINE, 0, 0)
check("a knob turned: the first block moves a quarter of the way (no step)", mvals() == [0.25, 0.125, 0, 0.0625], mvals())
for _ in range(40):
    e.call("gb_tick", ENGINE, 0, 0)
check("...and ~40 blocks later (0.2 s) the macros sit on their knobs: 1.0 0.5 0 0.25", mvals() == [1.0, 0.5, 0.0, 0.25], mvals())

# the OUT page: JOEBOX's three, then the four macros; any other list is left alone
LIST = 0x24076000
VT, CT = 0x24077000, 0x24077100
celltype = [0x26]
e.stub(CT, lambda: e.ret(celltype[0]))
e.w32(VT, CT | 1)
e.w32(DLY, VT)
fill = []


def munchi():
    l = e.arg(0)
    e.w32(l, 0)
    for pid in fill:
        n = e.r32(l)
        e.uc.mem_write(l + 4 + 12 * n, struct.pack("<HHHHI", pid, 0, 0, 0, 0))
        e.w32(l, n + 1)


e.stub(e.sym["munchi_list"], munchi)


def page(ids_):
    fill[:] = ids_
    e.call("gb_list", LIST, DLY)
    return [e.r16(LIST + 4 + 12 * i) for i in range(e.r32(LIST))]


check("DLY OUT page: Level, Low Cut, Output, then Macro 1..4", page([0x149, 0x14A, 0x148]) == [0x149, 0x14A, 0x148] + MACRO_IDS)
check("...the delay's own page (its knobs): untouched", page([0x197, 0x38, 0x32, 0x33]) == [0x197, 0x38, 0x32, 0x33])
celltype[0] = 0x4B
check("...the reverb's OUT page: untouched (the macros live on the delay's)", page([0x149, 0x14A, 0x148]) == [0x149, 0x14A, 0x148])

added = []
e.stub(0x08093EF6, lambda: added.append((e.arg(1), e.arg(2))))
e.stub(e.sym["munchi_defaults_last"], lambda: added.append(("joebox", e.arg(1))))
e.call("gb_dly_defaults", DLY, 0x1D3, 0)
check("delay cell defaults: JOEBOX's last add, then the four macros at 0", added == [("joebox", 0x1D3)] + [(m, 0) for m in MACRO_IDS], added)

# ---- Smash and Room left out (apply.py, GRAINBOX 07)
check("Smash and Room are not in the image (comp.c's and fx2.c's branches to them are gone, and their bank 2 code)",
      not any(k in e.sym for k in ("smash_block", "smash_reset", "room", "page_smash")))
check("Smash's Depth / Time are no longer registered", not {0x1EA, 0x1EB} & set(ids), [hex(i) for i in ids if i in (0x1EA, 0x1EB)])
check("Compressor: Off, Stock, Glue, Punch, Opto, Squash, Limit (no Smash)",
      [x[2] for x in lists if x[0] == 0xB4] == [["Off", "Stock", "Glue", "Punch", "Opto", "Squash", "Limit"]], lists[:1])
lists.clear()
regs.clear()
e.stub(0x0808C0D8, reg_list)        # this emulator is the second one (Freeze's): the registrars stubbed again
e.stub(0x0808C12C, lambda: regs.append((e.arg(1), e.cstr(e.arg(3)), (sp(0), sp(1)), e.cstr(sp(2)))))
e.stub(e.sym["b2_present"], value=1)
e.uc.mem_write(TEXT, b"Compressor:\0\0\0\0\0comp\0")
e.uc.mem_write(STACK, struct.pack("<II", 2, TEXT + 16))
e.call("fx2_register", 0x24001000, 0x198, TEXT, 0x080CEA68)
check("reverb Type: Plate alone, and none of Room's four knobs",
      [x[2] for x in lists] == [["Plate"]] and not {0x1D7, 0x1D8, 0x1D9, 0x1DA} & {r[0] for r in regs}, (lists, regs))
added.clear()
e.call("fx2_defaults_last", DLY, 0x1D2, 500)
check("reverb defaults: no Room knobs (Damping, then FX OUT's)", not {0x1D7, 0x1D8, 0x1D9, 0x1DA} & {a[0] for a in added}, added)
e.stub(0x08093EF6)

# an old project / settings with Smash or Room: back to Stock / Plate, on screen too (the next block)
SETTINGS = 0x24020088 + 0x8C90
ARR3 = 0x24075000
e.uc.mem_write(ARR3, struct.pack("<HHIHHI", 0xB4, 0, 7, 0x1D0, 0, 0))
e.w32(SETTINGS + 4, ARR3)
e.uc.mem_write(SETTINGS + 10, struct.pack("<H", 2))
celltype[0] = 0x4B
dstore([(0x198, 1), (0x1D2, 500)])
e.call("gb_tick", ENGINE, 0, 0)
check("Compressor saved as Smash: set back to Stock", e.r32(ARR3 + 4) == 1, e.r32(ARR3 + 4))
check("reverb Type saved as Room: set back to Plate", e.r32(ARR2 + 4) == 0, e.r32(ARR2 + 4))
e.uc.mem_write(ARR3 + 4, struct.pack("<I", 4))
celltype[0] = 0x26
dstore([(0x198, 1), (0x1D2, 500)])
e.call("gb_tick", ENGINE, 0, 0)
check("...anything else left alone: Compressor Opto, a non-reverb cell", e.r32(ARR3 + 4) == 4 and e.r32(ARR2 + 4) == 1)

print(f"\n{fails} failure(s)" if fails else "\nall passed")
sys.exit(1 if fails else 0)
