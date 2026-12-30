#!/bin/bash
# SPDX-License-Identifier: Apache-2.0
# Modified by TOS Network in 2026.

# Run from the Rattle workspace root. Check declared outputs without building the compiler.
set -euo pipefail
export LC_ALL=C
expected=$(mktemp)
trap 'rm -f "$expected"' EXIT

files() {
    bazel cquery --output=files --output_groups="$1" "$2" | sed 's|.*/||' | sort
}

# b depends on a. Neither a nor b.tests should contribute files to b's group.
# core is sliced, b.tests has no typing step, and the alignment library is unproved.
printf '%s\n' b.{contracts,theorem,typing} core.{contracts,theorem,typing} > "$expected"
files proof_artifacts 'set(//tests/programs/separate/b //library/core //tests/alignment:library)' | diff -u "$expected" -
printf '%s\n' b.tests.{contracts,theorem} > "$expected"
files proof_artifacts //tests/programs/separate/b:b.tests | diff -u "$expected" -

# Adding the group must keep the default outputs, which already include b.typing.
defaults=$(files default //tests/programs/separate/b)
printf '%s\n' "$defaults" b.contracts b.theorem | sort > "$expected"
files +proof_artifacts //tests/programs/separate/b | diff -u "$expected" -

# format defers proofs on a normal build. Requesting them must add all three files.
defaults=$(files default //tools/format:format)
printf '%s\n' "$defaults" format.{contracts,theorem,typing} | sort > "$expected"
files +proof_artifacts //tools/format:format | diff -u "$expected" -
