"""GRAINBOX overlay (src/gb_gran.c, src/gb_dsp.c) under Unicorn, on the JOEBOX tree it was built into.

Run from that tree (grainbox/build.sh copies it there and runs it). Real code runs for: the registration chain
(JOEBOX's comp_register, then ours), the pad defaults chain (JOEBOX's lfo_defaults, then ours), the grain start hook
and the bank 2 detune, the settings lookup (FUN_08093e9c) over a pad store built here, the CC attach and the reset.
Stubbed: stock's registrars and store add (recorded), the grain start itself (FUN_08057ab0: the grain keeps the rate
this test gives it), stock's attach and reset, b2_live (bank 2 present / absent), lfo_source.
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
P_PITCHRND, P_PMODE = 0x192, 0x193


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
e.stub(0x0808C0D8, lambda: regs.append((e.arg(1), e.cstr(e.arg(2)), [e.cstr(e.r32(e.arg(3) + 4 * i)) for i in range(sp(0))], e.cstr(sp(1)))))
e.stub(0x0808C12C, lambda: regs.append((e.arg(1), e.cstr(e.arg(3)), (sp(0), sp(1)), e.cstr(sp(2)))))
e.stub(0x0808C102, lambda: regs.append((e.arg(1), "", None, "")))
TEXT = 0x24070000
e.uc.mem_write(TEXT, b"Compressor:\0\0\0\0\0comp\0")
STACK_ARGS = struct.pack("<III", 0, 1, TEXT + 16)   # min, max, xml: the three stack arguments
from emu import STACK
e.uc.mem_write(STACK, STACK_ARGS)
e.call("gb_register", 0x24001000, 0xB4, 0, TEXT)
ids = [r[0] for r in regs]
check("JOEBOX's registration chain runs first (Compressor 0xb4 and the rest of comp_register's)", ids[0] == 0xB4 and len(ids) > 10, ids[:4])
check("then Pitch Rnd 0..100 % as \"grainpitchrnd\", Pitch Mode as \"grainpitchmode\" (GRAINBOX 01..03's saved names)",
      regs[-2] == (P_PITCHRND, "Pitch Rnd:", (0, 1000), "grainpitchrnd") and regs[-1][0] == P_PMODE and regs[-1][1] == "Pitch Mode:"
      and regs[-1][3] == "grainpitchmode", regs[-2:])
NAMES = ["Free", "Semi", "Oct", "5th+Oct", "Major", "Minor", "Pent", "Shimmr", "6th+Oct", "m7+Oct", "M7+Oct", "9th+Oct",
         "4th+5th", "5th+9th", "2 Oct", "2Oct+5", "Maj7", "Min7", "Add9", "5ths"]
check("Pitch Mode lists GRAINBOX 03's twenty sets in its order (a preset stores the index)", regs[-1][2] == NAMES, regs[-1][2])
check("no id is registered twice in that chain (ours collide with none of JOEBOX's)", len(ids) == len(set(ids)),
      sorted({i for i in ids if ids.count(i) > 1}))

# ---- pad defaults: JOEBOX's last add, its LFO defaults, then ours
added = []
e.stub(0x08093EF6, lambda: added.append((e.arg(1), e.arg(2))))
e.call("gb_pad_defaults", 0x24073000, 0xDC, 0)
check("pad defaults: JOEBOX's chain first, then Pitch Rnd 0 and Pitch Mode Free", added[0] == (0xDC, 0) and added[-2:] == [(P_PITCHRND, 0), (P_PMODE, 0)], added[-3:])
for site in (0x08093F26, 0x080949F0):
    check(f"a cell's settings store holds 128 entries (JOEBOX 2: 96, a Sample pad at 95) @{site:#x}",
          img[site - BASE:site - BASE + 2] == bytes.fromhex("8021"))

# ---- the grain
e2 = Emu(IMG, "out/cave.elf")
e = e2
e.uc.mem_map(0x38800000, 0x1000)
e.uc.mem_map(0x58024000, 0x1000)
e.uc.mem_map(0xC0000000, 0x90000)
e.w32(0x38800F70, 0xC0000000)
e.w32(0x38800F74, 0xC0000000 ^ 0x5052534D)
PAD, VOICE, GRAIN, ARR, SRC = 0x24030000, 0x24034000, 0x24035000, 0x24072000, 0x24036000
live = [1]
e.stub(0x08057AB0)                                   # stock's grain start: the grain keeps what the test put there
e.stub(e.sym["b2_live"], lambda: e.ret(live[0]))
e.stub(e.sym["lfo_source"], lambda: e.ret(SRC))
STORE0 = 0x24020088 + 0x1840                         # pad 0's app store


def store(entries, pad=0):
    a = ARR + 0x400 * pad
    e.uc.mem_write(a, b"".join(struct.pack("<HHI", k, 0, v & 0xFFFFFFFF) for k, v in entries))
    st = STORE0 + (pad >> 2) * 0xF0 + (pad & 3) * 0x30
    e.w32(st + 4, a)
    e.uc.mem_write(st + 10, struct.pack("<H", len(entries)))


def pad(granular=1, slots=()):
    e.uc.mem_write(PAD, bytes(0x600))
    e.w32(PAD + 0x18, 0)                             # pad 0 (row 0, col 0)
    e.uc.mem_write(PAD + 0x589, bytes([granular]))
    for i, (amount, target, source) in enumerate(slots):
        e.uc.mem_write(PAD + 0x4EC + 12 * i, struct.pack("<fHHB3x", amount, target, source, 0))
    e.w32(PAD + 0x54C, len(slots))


def cpu(woke=0, nom=0, now=0):
    e.w32(0x2405FFD0, 0x43505534)
    e.w32(0x2405FFD4, woke)
    e.w32(0x2405FFDC, nom)
    e.w32(0xE0001004, now)


def grains(n=400, block=True):
    out = []
    for i in range(n):
        if block:                                    # a new audio block for each grain: the knobs are read again
            e.w32(0x2405FFD4, e.r32(0x2405FFD4) + 1)
            e.w32(0xE0001004, e.r32(0x2405FFD4))
        e.uc.mem_write(GRAIN, bytes(0x40) + struct.pack("<f", 1.0))
        e.uc.mem_write(GRAIN + 0x24, struct.pack("<f", 1.0))
        e.uc.mem_write(STACK, struct.pack("<II", 0, GRAIN))   # x and the grain: the two stack arguments
        e.call("gb_grain_start", PAD, 0, VOICE, 1)
        out.append(round(struct.unpack("<f", e.uc.mem_read(GRAIN + 0x24, 4))[0], 4))
    return out


def semis(rates):
    import math
    return sorted({round(12 * math.log2(r), 2) for r in rates})


cpu(1, 0, 1)
pad()
store([(0x9C, 1)])
check("a project from before GRAINBOX (no entries): every grain as stock set it", set(grains(50)) == {1.0})
store([(P_PITCHRND, 1000), (P_PMODE, 2)])
check("Oct at 100 %: grains an octave down, as they are, an octave up", semis(grains()) == [-12.0, 0.0, 12.0], semis(grains(100)))
store([(P_PITCHRND, 1000), (P_PMODE, 3)])
check("5th+Oct at 100 %: -12 -7 0 7 12", semis(grains()) == [-12.0, -7.0, 0.0, 7.0, 12.0], semis(grains(100)))
store([(P_PITCHRND, 1000), (P_PMODE, 7)])
check("Shimmr: up only (0, +12)", semis(grains()) == [0.0, 12.0], semis(grains(100)))
store([(P_PITCHRND, 1000), (P_PMODE, 14)])
r = grains(800)
check("2 Oct at 100 %: -24 -12 0 12 24, the top one at the 4x cap exactly", semis(r) == [-24.0, -12.0, 0.0, 12.0, 24.0] and max(r) == 4.0, semis(r))
store([(P_PITCHRND, 1000), (P_PMODE, 19)])
r = grains(800)
check("5ths (7, 14, 21) at 100 %: every grain at most 4x (GRAINBOX 03 allowed 8x)", max(r) <= 4.0 and semis(r) == [-21.0, -14.0, -7.0, 0.0, 7.0, 14.0, 21.0], (max(r), semis(r)))
store([(P_PITCHRND, 300), (P_PMODE, 0)])
r = grains()
check("Free at 30 %: a spread within +-3.6 semitones, not snapped", len(set(r)) > 100 and max(abs(s) for s in semis(r)) <= 3.61, semis(r)[:3])
store([(P_PITCHRND, 0), (P_PMODE, 3)])
check("Pitch Rnd 0: nothing moves, whatever the mode", set(grains(50)) == {1.0})
pad(granular=0)
store([(P_PITCHRND, 1000), (P_PMODE, 2)])
check("a Sample pad that is not Granular: untouched", set(grains(50)) == {1.0})
pad()
live[0] = 0
check("bank 2 missing or another build's: grains as stock's", set(grains(50)) == {1.0})
live[0] = 1

# the load guard: the block has used 80 % of its time already
cpu(1000, 100000, 1000 + 80000)
store([(P_PITCHRND, 1000), (P_PMODE, 14)])
r = grains(300, block=False)
check("load guard (block 80 % gone): no grain detuned upward, downward ones still are", max(r) == 1.0 and min(r) == 0.25, semis(r))
cpu(1000, 100000, 1000 + 50000)
r = grains(300, block=False)
check("...at 50 %: upward again", max(r) == 4.0)

# modulation: the pad's slot list (LFO2 at 0.5 on Pitch Rnd, knob at 0) and a CC through the attach
cpu(1, 0, 1)
store([(P_PITCHRND, 0), (P_PMODE, 2)])
e.uc.mem_write(SRC + 4, struct.pack("<f", 1.0))
pad(slots=[(1.0, P_PITCHRND, 5)])
check("LFO2 routed to Pitch Rnd (at its peak, amount 100 %) with the knob at 0: grains move", semis(grains()) == [-12.0, 0.0, 12.0])
pad()
e.stub(0x0805511C)
from unicorn.arm_const import UC_ARM_REG_S0
e.uc.reg_write(UC_ARM_REG_S0, struct.unpack("<I", struct.pack("<f", 1.0))[0])
e.call("gb_attach", PAD, SRC, P_PITCHRND, 1)
check("a CC slot on Pitch Rnd (through the class A pad's attach): grains move", semis(grains()) == [-12.0, 0.0, 12.0])
e.w32(PAD, 0x080D06C8)
e.stub(0x08076080)
e.call("gb_reset", PAD + 0x2F4)
check("...and a preset load (the pad's reset) forgets it", set(grains(50)) == {1.0})

# where the state is: lfo.c's block, its last 0x400, past what JOEBOX's lfo_state uses (check.py measures that)
check("state in lfo.c's block tail (master block + 0x56800 + 0xc00)", e.r32(STATE) == 0x47424731, hex(e.r32(STATE)))

print(f"\n{fails} failure(s)" if fails else "\nall passed")
sys.exit(1 if fails else 0)
