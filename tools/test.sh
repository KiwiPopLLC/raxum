#!/bin/bash
# Rokio is a build dependency for the network demo. The core has no I/O.
set -euo pipefail
runner=()
if [[ $(uname -m) != x86_64 ]]; then
    runner=("$(command -v qemu-x86_64-static || command -v qemu-x86_64)" -cpu max)
fi
build=(python3 ../rokio/tools/build.py --rattle ../rattle --crate raxum=src/lib.rt)
"${build[@]}" --out build/router tests/main.rt
timeout 5 "${runner[@]}" build/router
"${build[@]}" --out build/hello \
    --crate raxum_rokio,rokio,raxum=transport/lib.rt \
    --crate ravel=../ravel/src/lib.rt \
    --crate ravel_json,ravel=../ravel-json/src/lib.rt \
    examples/hello/main.rt
python3 tests/server.py "${runner[@]}" build/hello
