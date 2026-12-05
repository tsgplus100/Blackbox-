"""Put the GRAINBOX overlay into a JOEBOX source tree, after checking that tree still has room for it.

  python3 grainbox/apply.py <joebox-dir>

Copies src/gb_*.c, src/gb.h, patches/grainbox.py and test_grainbox.py in; names the release GRAINBOX (src/release.h);
adds gb_dsp to bank 2 (build.sh's BANK2_SRCS). Those last two are the only JOEBOX files it edits, one line each.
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


def main():
    if len(sys.argv) != 2:
        fail("usage: python3 grainbox/apply.py <joebox-dir>")
    j = os.path.abspath(sys.argv[1])
    src = os.path.join(j, "src")
    for f in ("build.sh", "patch.py", "src/lfo.c", "src/master.c", "src/comp.c", "src/release.h", "patches/duck.py", "patches/comp.py",
              "patches/munchi.py"):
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
    if 'bytes.fromhex("6021")' not in duck:
        fail("JOEBOX changed the settings stores' size (patches/duck.py no longer makes them 96): check grainbox.py's 128")

    # ---- copy in
    for f in ("gb_gran.c", "gb_dsp.c", "gb_macro.c", "gb.h"):
        shutil.copy(os.path.join(GB, "src", f), src)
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
