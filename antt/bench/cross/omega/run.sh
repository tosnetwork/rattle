#!/usr/bin/env bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

# Run with the four binaries on PATH. Keep each input and log for inspection.
set -euo pipefail
unset CDPATH
here=$(cd "$(dirname "$0")" && pwd -P)
mkdir -- "${1:?give a new results directory}"
cd -- "$1"
root=$PWD
for tool in antt antt-core lean leanchecker; do
    sha256sum "$(type -P "$tool")"
done
lean --version
sha256sum "$here"/{Paired.antt.in,Paired.lean,Evaluate.lean} "$here/../../../lib/src/Path.antt"

measure() {
    local phase=$1
    shift
    timeout -k 5 60 /usr/bin/time -f '%e %M %x' -o "$phase.time" "$@" >"$phase.out" 2>"$phase.err"
    printf '%s %s ' "$round" "$phase"
    cat "$phase.time"
}

reject() {
    local tool=$1 pattern=$2
    shift 2
    local status=0
    timeout -k 5 60 "$@" >"$tool.log" 2>&1 || status=$?
    [[ $status == 1 ]]
    grep -qF "$pattern" "$tool.log"
}

prepare() {
    mkdir "$root/$1"
    cd "$root/$1"
    mkdir src
    ln -s "$here/../../../lib" std
    export ANTT_CACHE_DIR="$PWD/cache" LEAN_PATH="$PWD"
    echo '{"name":"paired","mounts":{"std":"std"},"native-extensions":["nat"]}' >antt-project.json
}

prepare negative
sed 's/p + 7/p + 8/' "$here/Paired.antt.in" >src/Lib.antt
sed 's/p + 7/p + 8/' "$here/Paired.lean" >FalseBound.lean
reject antt 'TacticRefused: in `a_quotient`: `omega`' antt check -j 1 src
reject lean 'omega could not prove the goal' lean -j1 FalseBound.lean

antt_phases() {
    measure antt-build antt check -j 1 src
    measure antt-replay antt-core --allow-native-ext nat --show paired.a_quotient --show paired.no_half "$ANTT_CACHE_DIR"
    grep -qx passed antt-replay.out
    [[ $(grep -c '^-- it rests on .*axioms: none$' antt-replay.out) == 2 ]]
    measure antt-eval antt nf src/Lib.antt rounded
    [[ $(cat antt-eval.out) == 8 ]]
}

lean_phases() {
    measure lean-build lean -j1 -o Paired.olean Paired.lean
    for theorem in a_quotient no_half; do
        grep -Fxq "'$theorem' depends on axioms: [propext, Classical.choice, Quot.sound]" lean-build.out
    done
    measure lean-replay leanchecker -v Paired
    grep -qx 'replaying Paired' lean-replay.out
    measure lean-eval lean -j1 --run Evaluate.lean
    [[ $(cat lean-eval.out) == 8 ]]
}

echo 'round phase seconds peak_KiB exit'
for round in 1 2 3 4 5; do
    prepare "$round"
    cp "$here/Paired.antt.in" src/Lib.antt
    cp "$here"/{Paired.lean,Evaluate.lean} .
    if (( round % 2 )); then
        antt_phases
        lean_phases
    else
        lean_phases
        antt_phases
    fi
    sha256sum Paired.olean cache/*.oantt >proofs.sha256
done
