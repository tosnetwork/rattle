#!/usr/bin/env bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

# Run from rattle/. Keep the tracked example untouched.
set -euo pipefail
example=examples/contract_bounds
scratch=$(mktemp -d examples/bounds_XXXXXXXX)
trap 'rm -rf -- "$scratch"' EXIT
cp -R "$example"/{BUILD.bazel,src,proofs} "$scratch/"
file=$scratch/src/main.rt

build() {
    bazel build --define checked=off "//$scratch:contract_bounds"
}

python3 "$example/bounds.py" "$file"
build
sed -i 's/^    42$/    0/' "$file"
status=0
build >"$scratch/wrong.log" 2>&1 || status=$?
if [[ $status != 1 ]] || ! grep -F '⟦result ≡ 42⟧ where result = 0' "$scratch/wrong.log"; then
    cat "$scratch/wrong.log" >&2
    exit 1
fi

sed -i 's/x < 101/x < 100/' "$file"
status=0
python3 "$example/bounds.py" "$file" || status=$?
[[ $status == 1 ]]
build
