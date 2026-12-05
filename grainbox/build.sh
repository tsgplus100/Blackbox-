#!/bin/sh
# GRAINBOX on JOEBOX: apply the overlay to a JOEBOX source tree, build, patch, test, and make the release patch.
#
#   grainbox/build.sh <joebox-dir> <NN>        e.g. grainbox/build.sh ../blackbox-mod 04
#
# The JOEBOX tree needs firmware/BLACKBOX-3.1.9.bin (stock, from 1010music) and arm-none-eabi-gcc, as JOEBOX's own
# build does. Output: <joebox-dir>/docs/blackbox-mod-grainbox-NN.json, the patch for the browser patcher / apply.py.
set -e
GB=$(cd "$(dirname "$0")" && pwd)
J=$(cd "$1" && pwd)
NN=${2:?release number, e.g. 04}

python3 "$GB/apply.py" "$J"
cd "$J"

# JOEBOX's own patch list, from its README's build section, with ours just before `cave`
SETS=$(grep -m1 '^python3 patch.py ' README.md | sed 's/^python3 patch.py //')
case " $SETS " in *" cave "*) ;; *) echo "grainbox: no patch list with cave in $J/README.md"; exit 1 ;; esac
SETS=$(echo " $SETS " | sed 's/ cave / grainbox cave /' | sed 's/^ //; s/ $//')
OUT="out/$(echo "$SETS" | tr ' ' '+')"

RELEASE=1 BANK2_NEW=1 ./build.sh
python3 patch.py $SETS
BANK2_NEW=1 python3 test_grainbox.py
python3 make_patch.py "$OUT/BLACKBOX.bin" "GRAINBOX $NN" --extra out/BBEXTRA.BIN
ls docs/*grainbox*"$NN"*.json
