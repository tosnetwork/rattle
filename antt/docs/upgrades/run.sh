#!/usr/bin/env bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

# Exercise this fixed set of library pairs. Each case gets a fresh project.
set -euo pipefail
unset CDPATH
here=$(cd "$(dirname "$0")" && pwd -P)
mkdir -- "${1:?give a new directory for the projects and logs}"
cd -- "$1"
root=$PWD

project() {
    mkdir "$root/$1"
    cd "$root/$1"
    mkdir src
    export ANTT_CACHE_DIR=$PWD/cache
    echo '{"name":"trial","native-extensions":["nat"]}' >antt-project.json
    cp "$here/Old.antt" src/Old.antt
    cp "$here/$2.antt" src/New.antt
    printf '%s\n' '-- Copyright 2026 TOS Network' 'mod Old' 'mod New' >src/Lib.antt
}

check() {
    antt check -j 1 src >check.log 2>&1
}

replay() {
    antt-core --allow-native-ext nat --show "$1" "$ANTT_CACHE_DIR" >replay.log 2>&1
    grep -qx passed replay.log
}

compare() {
    project "$1" "$2"
    cp "$here"/{Api,Client}.antt src/
    printf '%s\n' 'mod Api' 'mod Client' >>src/Lib.antt
    if [[ $1 == Opened ]]; then
        sed -i '/^outputs x/i unfolding New.promises' src/Api.antt
    fi
    local status=0
    check || status=$?
    if [[ $status == 0 ]]; then
        replay trial.Client.at75
        verdict=compatible
        return
    fi
    [[ $status == 1 ]]
    grep -Eq 'src/Api.antt:.*TacticRefused: in `(inputs|outputs)`: `omega`' check.log
    verdict=inconclusive
    local goal probe
    for goal in inputs outputs; do
        if ! grep -Fq "TacticRefused: in \`$goal\`: \`omega\`" "$root/$1/check.log"; then
            continue
        fi
        case "$goal" in
            inputs) probe=LostInput ;;
            outputs) probe=LostOutput ;;
        esac
        project "$1-$probe" "$2"
        cp "$here/$probe.antt" src/Probe.antt
        echo 'mod Probe' >>src/Lib.antt
        status=0
        check || status=$?
        if [[ $status == 0 ]]; then
            replay trial.Probe.witness
            verdict="breaking ($goal)"
            return
        fi
        [[ $status == 1 ]]
        grep -Fq 'TacticRefused: in `witness`' check.log
    done
}

expect() {
    compare "$1" "$2"
    echo "$1 $verdict"
    [[ $verdict == "$3" ]]
}

expect Baseline Old compatible
expect Wider Wider compatible
expect Narrow Narrow 'breaking (inputs)'
expect Weaker Weaker 'breaking (outputs)'
expect Opaque Opaque inconclusive
expect Opened Opaque compatible
cmp "$root/Baseline/src/Client.antt" "$root/Wider/src/Client.antt"
