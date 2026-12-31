#!/usr/bin/env bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
ulimit -c 0
work=$(mktemp -d)
trap 'rm -r -- "$work"' EXIT
install -m 755 bazel-bin/examples/filter_launch/one "$work/one"
"${CC:-cc}" -std=c11 -Wall -Wextra -Werror -O2 -Wl,-z,now \
    examples/filter_launch/policy.c -o "$work/policy"
(
    cd "$work"
    run() {
        local name=$1 expected=$2 status=0
        shift 2
        timeout 5 "$@" >"$name.out" || status=$?
        printf '%s exit %s\n' "$name" "$status"
        test "$status" = "$expected"
    }
    run before 0 ./one
    run allowed 0 ./policy y
    run denied 41 ./policy n
    run invalid 0 ./policy i 2>invalid.err
    printf 'stage=2 errno=22\n' | cmp - invalid.err
    run after 0 ./one
    printf 'filter-ok\n' | cmp - before.out
    cmp before.out allowed.out
    cmp before.out after.out
    test ! -s denied.out
    test ! -s invalid.out
)
