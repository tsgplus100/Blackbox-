#!/bin/sh
# Build, certify and convert the LIV machines (MDS 1.1).
#
#   ./build.sh                 all nine: LIV-PS, LIV-GR, LIV-ST x inputs A, B, A+B
#   ./build.sh LIV-PS M        one machine, one source (A, B or M = A+B)
#   ./build.sh LIV-PS M --quick   assemble and run the certifier's quick check only
#
# Needs (same toolchain as murdenihcam's RAM machines):
#   DSP_TOOLS  folder with Motorola/Freescale asm56300 and cldlod (Windows .exe;
#              on macOS/Linux they run under wine)
#   MDS_TOOLS  a built checkout of https://github.com/jmamma/mds-tools
#              (tools/mds_pack.py, tools/mds_to_syx.py, build/mds-certifier)
#   SLOT       USR slot written into the .syx (default 1; MACHINE MGR RECV
#              puts it in the selected slot anyway)
set -e
cd "$(dirname "$0")"
ROOT=$(pwd)
DSP_TOOLS=${DSP_TOOLS:?set DSP_TOOLS to the folder holding asm56300(.exe) and cldlod(.exe)}
MDS_TOOLS=${MDS_TOOLS:?set MDS_TOOLS to a built mds-tools checkout}
SLOT=${SLOT:-1}
PY=${PYTHON:-python3}

run_exe() {     # run a DSP tool natively, or its .exe under wine
    tool=$1; shift
    if [ -x "$DSP_TOOLS/$tool" ]; then "$DSP_TOOLS/$tool" "$@"
    else wine "$DSP_TOOLS/$tool.exe" "$@"; fi
}
CERT="$MDS_TOOLS/build/mds-certifier"
[ -x "$CERT" ] || CERT="$MDS_TOOLS/build/Release/mds-certifier.exe"

build_one() {   # $1 machine dir, $2 source A|B|M, $3 --quick
    m=$1; v=$2
    out="$ROOT/build/$m"
    mkdir -p "$out" "$ROOT/syx"
    name=$($PY "$ROOT/make_variant.py" "$ROOT/$m" "$v" "$out")
    stem=${name%_*}
    cp "$ROOT/$m/$stem.asm56k" "$ROOT/$m/tables.inc" "$ROOT/shared/"*.inc "$out/"
    cd "$out"
    run_exe asm56300 -a -b -l "$name.asm" > "$name.asm_out.txt" 2>&1 || true
    if grep -i "error" "$name.asm_out.txt"; then echo "$name: assembly failed"; exit 1; fi
    if [ "$3" = "--quick" ]; then
        $PY "$MDS_TOOLS/tools/mds_pack.py" "$name.json" "$name.cld" --dsp-tools "$DSP_TOOLS" \
            --bitmap "$ROOT/$m/$stem.pbm" -o "${name}_uncert.mds"
        "$CERT" --quick "${name}_uncert.mds"
    else
        $PY "$MDS_TOOLS/tools/mds_pack.py" "$name.json" "$name.cld" --dsp-tools "$DSP_TOOLS" \
            --bitmap "$ROOT/$m/$stem.pbm" --certify --certifier "$CERT" \
            --report "${name}_cert.json" -o "$name.mds"
        $PY "$MDS_TOOLS/tools/mds_to_syx.py" "$name.mds" --slot "$SLOT" -o "$ROOT/syx/$name.syx"
        echo "$ROOT/syx/$name.syx"
    fi
    cd "$ROOT"
}

if [ -n "$1" ]; then
    build_one "$1" "${2:-M}" "$3"
else
    for m in LIV-PS LIV-GR LIV-ST; do
        for v in A B M; do build_one $m $v; done
    done
fi
