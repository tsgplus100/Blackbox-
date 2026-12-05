"""Put the GRAINBOX overlay into a JOEBOX source tree, after checking that tree still has room for it.

  python3 grainbox/apply.py <joebox-dir>

Copies src/gb_*.c, src/gb.h, patches/grainbox.py and test_grainbox.py in; names the release GRAINBOX (src/release.h);
adds gb_dsp to bank 2 (build.sh's BANK2_SRCS); with DROP_SMASH_ROOM, the checked one-line edits below (SMASH_ROOM_EDITS).
Then checks, and stops before anything is built if one fails:
  - the parameter ids (gb.h) are not in JOEBOX's sources;
  - the state's place (the last 0x400 bytes of lfo.c's 0x1000-byte block) is past what lfo.c's state uses;
  - the hook sites still hold what grainbox.py expects (patch.py checks every byte when it runs; this is the early
    warning for the ones that are JOEBOX's own hooks: comp_register, lfo_defaults);
  - a Sample pad's defaults still fit a 128-entry store with ours.
Plain Python, no build needed for the checks but the lfo_state one (arm-none-eabi-gcc).
"""
import os
import re
import shutil
import subprocess
import sys
import tempfile

GB = os.path.dirname(os.path.abspath(__file__))


def fail(msg):
    sys.exit(f"grainbox: {msg}")


# GRAINBOX 07: the master compressor's Smash model and the reverb's Room type are left out, to free code space. Set
# to False (and rebuild from a clean JOEBOX tree) to have them back exactly as JOEBOX ships them.
DROP_SMASH_ROOM = True

# (file, JOEBOX's text, ours). Each must be in the file exactly once, or (rebuilding an applied tree) ours already is.
SMASH_ROOM_EDITS = [
    # Smash: the list shows Off .. Limit. The array keeps "Smash" at 7, so an old setting of 7 still has a name until
    # gb_tick puts it back to Stock; 7 takes Stock's branch, which leaves Smash's own branch dead (the compiler drops it).
    ("src/comp.c", "b2_present() ? comp_names : comp_names_none, 3 + MODELS, xml);",
     "b2_present() ? comp_names : comp_names_none, 2 + MODELS, xml);   /* GRAINBOX: no Smash */"),
    ("src/comp.c",
     '    fw_register_num(table, PARAM_SMASH_DEPTH, TYPE_PCT, "Depth:", 0, 1000, "smashdepth");\n'
     '    fw_register_num(table, PARAM_SMASH_TIME, TYPE_PCT, "Time:", 0, 1000, "smashtime");\n',
     "    /* GRAINBOX: no Smash Depth / Time */\n"),
    ("src/comp.c",
     "    fw_store_add(store, PARAM_SMASH_DEPTH, 500);\n"
     "    fw_store_add(store, PARAM_SMASH_TIME, 500);\n",
     "    /* GRAINBOX: no Smash defaults */\n"),
    ("src/comp.c", "    if (model < 2 || model > MODEL_SMASH) {",
     "    if (model < 2 || model >= MODEL_SMASH) {   /* GRAINBOX: Smash runs as Stock */"),
    ("src/master.c",
     "static const uint16_t page_smash[] = {P_COMP, P_SMASH_DEPTH, P_SMASH_TIME, P_THRESH, P_CLIPPER, P_CLIP, P_SHAPE, 0};\n",
     "/* GRAINBOX: no Smash page */\n"),
    ("src/master.c", "fw_setting(SETTINGS, P_COMP) == COMP_SMASH ? page_smash : page_comp;", "page_comp;"),
    # Room: the Type list is Plate alone, Room's four knobs are neither registered nor defaulted, and any Type but
    # Plate plays the plate (Room's branch is dead: the compiler drops it)
    ("src/fx2.c", "b2_present() ? fx2_names : fx2_names_none, ALGS, xml);",
     "b2_present() ? fx2_names : fx2_names_none, 1, xml);   /* GRAINBOX: no Room */"),
    ("src/fx2.c",
     '    fw_register_num(table, P_SIZE, TYPE_PCT, "Size:", 0, 1000, "roomsize");\n'
     '    fw_register_num(table, P_MOD, TYPE_PCT, "Mod:", 0, 1000, "roommod");\n'
     '    fw_register_num(table, P_EARLY, TYPE_PCT, "Early:", 0, 1000, "roomearly");\n'
     '    fw_register_num(table, P_WIDTH, TYPE_PCT, "Width:", 0, 1000, "roomwidth");\n',
     "    /* GRAINBOX: no Room knobs */\n"),
    ("src/fx2.c",
     "    fw_store_add(store, P_SIZE, 500);\n"
     "    fw_store_add(store, P_MOD, 300);\n"
     "    fw_store_add(store, P_EARLY, 500);\n"
     "    fw_store_add(store, P_WIDTH, 1000);\n",
     "    /* GRAINBOX: no Room defaults */\n"),
    ("src/fx2.c", "    if (alg >= ALGS || (alg == ALG_ROOM && !b2_live()))",
     "    if (alg != ALG_PLATE)   /* GRAINBOX: no Room */"),
    # their bank 2 code goes too (nothing else calls it; the link fails if something still did)
    ("build.sh", " rev4 smash relapse ", " rev4 relapse "),
    ("build.sh", " transient fx2_room compm ", " transient compm "),
]


# GRAINBOX 13: JOEBOX's fallback when bank 2 is not live (no BBEXTRA.BIN installed, or one that could not be written)
# calls stock's per-voice filter, which reads two pointers at object +0x60 / +0x64 (its constructor FUN_080760a0 sets
# them to object + 4 and + 0x18). JOEBOX keeps the voice's rate and its machine state there (voice_read_a, clip_read),
# so the fallback faulted on the first note: an older unit with GRAINBOX 08+ reset on every pad (fault PC 0x0807636a).
FILTER_FALLBACK = ("src/filter.c",
    "    if (!b2_live()) {\n"
    "        fw_filter(obj, buf);     /* filter_dsp.c is in bank 2: stock's filter without it */\n"
    "        return;\n"
    "    }\n",
    "    if (!b2_live()) {            /* filter_dsp.c is in bank 2: stock's filter without it */\n"
    "        uint32_t *p = (uint32_t *)(obj + 0x60), rate = p[0], z = p[1];   /* GRAINBOX: stock's two pointers */\n"
    "        p[0] = (uint32_t)(obj + 4);                                       /* back for the call (FUN_080760a0) */\n"
    "        p[1] = (uint32_t)(obj + 0x18);\n"
    "        fw_filter(obj, buf);\n"
    "        p[0] = rate;\n"
    "        p[1] = z;\n"
    "        return;\n"
    "    }\n")


def edit(j, f, old, new, what):
    p = os.path.join(j, f)
    t = open(p).read()
    n = t.count(old)
    if n == 1:
        open(p, "w").write(t.replace(old, new))
    elif n or new not in t:
        fail(f"{f} changed ({old.strip()[:60]!r} found {n} times): {what}")


def drop_smash_room(j):
    for f, old, new in SMASH_ROOM_EDITS:
        p = os.path.join(j, f)
        t = open(p).read()
        n = t.count(old)
        if n == 1:
            open(p, "w").write(t.replace(old, new))
        elif n or new not in t:
            fail(f"{f} changed ({old.strip()[:60]!r} found {n} times): Smash / Room can not be taken out safely")
    for f in ("src/smash.c", "src/fx2_room.c"):
        if os.path.exists(os.path.join(j, f)):
            os.remove(os.path.join(j, f))


def main():
    if len(sys.argv) != 2:
        fail("usage: python3 grainbox/apply.py <joebox-dir>")
    j = os.path.abspath(sys.argv[1])
    src = os.path.join(j, "src")
    for f in ("build.sh", "patch.py", "src/lfo.c", "src/master.c", "src/comp.c", "src/release.h", "patches/duck.py", "patches/comp.py",
              "patches/munchi.py", "patches/solo.py"):
        if not os.path.exists(os.path.join(j, f)):
            fail(f"{j} does not look like a JOEBOX tree: no {f}")

    # ---- ids: ours must not appear in JOEBOX's own sources (a computed id would not show here: test_grainbox.py
    # runs the registration and checks no id is registered twice)
    gbh = open(os.path.join(GB, "src", "gb.h")).read()
    ids = {k: int(v, 16) for k, v in re.findall(r"#define (P_\w+)\s+(0x[0-9a-fA-F]+)", gbh)}
    for name in os.listdir(src):
        if name.startswith("gb_") or name == "gb.h" or not name.endswith((".c", ".h", ".S", ".cpp")):
            continue
        text = open(os.path.join(src, name), errors="replace").read().lower()
        for k, v in ids.items():
            if re.search(rf"\b{v:#x}\b", text):
                fail(f"{k} = {v:#x} (gb.h) is used by JOEBOX's src/{name}: pick another free id (see grainbox/README.md)")

    # ---- the state's place: lfo.c's block, 0x1000 bytes at LFO_OFFSET 0x56800; ours is its last 0x400
    lfo = open(os.path.join(src, "lfo.c")).read()
    if "#define LFO_OFFSET 0x56800u" not in lfo or "<= 0x1000" not in lfo:
        fail("lfo.c's block moved or changed size: gb_gran.c's GB_OFFSET needs a new home")
    with tempfile.TemporaryDirectory() as tmp:
        probe = os.path.join(tmp, "probe.c")
        open(probe, "w").write(f'#include "{os.path.join(src, "lfo.c")}"\n'
                               "_Static_assert(sizeof(struct lfo_state) <= 0xc00, \"lfo_state reaches GRAINBOX's state\");\n")
        r = subprocess.run(["arm-none-eabi-gcc", "-mcpu=cortex-m7", "-mthumb", "-mfloat-abi=hard", "-mfpu=fpv5-d16", "-Os",
                            "-ffreestanding", "-nostdlib", "-fno-builtin", "-w", "-DB2_ID=0", "-DPUBLIC_BUILD=1",
                            f"-I{src}", "-c", "-o", os.path.join(tmp, "probe.o"), probe], capture_output=True, text=True)
        if r.returncode:
            fail("lfo.c's state no longer leaves its last 0x400 bytes free (or the probe did not build):\n" + r.stderr[-800:])

    # ---- JOEBOX's own hooks we chain after
    if 'hook(0x0808D350, 0x0808C12C, "comp_register")' not in open(os.path.join(j, "patches", "comp.py")).read():
        fail("patches/comp.py no longer hooks the Compressor registration @0x0808d350 with comp_register")
    duck = open(os.path.join(j, "patches", "duck.py")).read()
    for site in ("0x0809423C", "0x080943B4"):
        if f'hook({site}, 0x08093EF6, "lfo_defaults")' not in duck:
            fail(f"patches/duck.py no longer hooks the pad defaults @{site} with lfo_defaults")
    for need in ('hook(0x0804CE74, 0x08053164, "duck_block")', 'bytes.fromhex("10210091")', 'bytes.fromhex("102b")',
                 'bytes.fromhex("1020")', "duck_source_names", "duck_source_codes"):
        if need not in duck:
            fail(f"patches/duck.py changed ({need} not found): the macros chain after its control tick and Source list")
    munchi = open(os.path.join(j, "patches", "munchi.py")).read()
    for need in ('hook(0x08098E72, 0x080A50FC, "munchi_list")', 'hook(0x08094494, 0x08093EF6, "munchi_defaults_last")'):
        if need not in munchi:
            fail(f"patches/munchi.py changed ({need} not found): the macros chain after it")
    solo = open(os.path.join(j, "patches", "solo.py")).read()
    if 'word(sym["meter_view_tick"] | 1)' not in solo or "0x080F0F10" not in solo:
        fail("patches/solo.py no longer puts meter_view_tick on the Mixer view's slot 0: the Mixer macros chain after it")
    if 'word(sym["meter_view_draw"] | 1)' not in solo or "0x080F0F14" not in solo:
        fail("patches/solo.py no longer puts meter_view_draw on the Mixer view's slot 1: the macro faders are drawn after it")
    if 'bytes.fromhex("6021")' not in duck:
        fail("JOEBOX changed the settings stores' size (patches/duck.py no longer makes them 96): check grainbox.py's 128")

    # ---- JOEBOX's bank-2-less filter fallback made safe (GRAINBOX 13)
    edit(j, *FILTER_FALLBACK, "the filter fallback can not be fixed: check filter_process in JOEBOX's filter.c")

    # ---- Smash and Room out (GRAINBOX 07, "por ahora")
    if DROP_SMASH_ROOM:
        drop_smash_room(j)

    # ---- copy in
    for f in ("gb_gran.c", "gb_dsp.c", "gb_macro.c", "gb.h"):
        shutil.copy(os.path.join(GB, "src", f), src)
    if not DROP_SMASH_ROOM:
        with open(os.path.join(src, "gb.h"), "a") as h:
            h.write("#define GB_KEEP_SMASH_ROOM 1\n")
    shutil.copy(os.path.join(GB, "patches", "grainbox.py"), os.path.join(j, "patches"))
    shutil.copy(os.path.join(GB, "test_grainbox.py"), j)

    # ---- the two one-line edits
    rel = os.path.join(src, "release.h")
    t = open(rel).read()
    t2 = re.sub(r'#define RELEASE_NAME "[^"]*"', '#define RELEASE_NAME "GRAINBOX"', t)
    if t2 == t and '"GRAINBOX"' not in t:
        fail("src/release.h has no RELEASE_NAME to rename")
    open(rel, "w").write(t2)
    bs = os.path.join(j, "build.sh")
    t = open(bs).read()
    if not re.search(r'^BANK2_SRCS="[^"]*\bgb_dsp\b', t, re.M):
        t2 = re.sub(r'^(BANK2_SRCS="[^"]*)"', r'\1 gb_dsp"', t, count=1, flags=re.M)
        if t2 == t:
            fail("build.sh has no BANK2_SRCS line to add gb_dsp to")
        open(bs, "w").write(t2)
    print(f"grainbox: overlay applied to {j}")


if __name__ == "__main__":
    main()
