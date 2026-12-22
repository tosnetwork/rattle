#!/bin/bash
# SPDX-License-Identifier: Apache-2.0

# Run from the Rattle workspace root. Check declared outputs without building the compiler.
set -euo pipefail
export LC_ALL=C

files() {
    bazel cquery --output=files --output_groups="$1" "$2" | sed 's|.*/||' | sort
}

# b depends on a. Neither a nor b.tests should contribute files to b's group.
# core is sliced, b.tests has no typing step, and the alignment library is unproved.
files proof_artifacts 'set(//tests/programs/separate/b //library/core //tests/alignment:library)' |
    diff -u <(printf '%s\n' b.{contracts,theorem,typing} core.{contracts,theorem,typing}) -
files proof_artifacts //tests/programs/separate/b:b.tests |
    diff -u <(printf '%s\n' b.tests.{contracts,theorem}) -

# Adding the group must keep the default outputs, which already include b.typing.
defaults=$(files default //tests/programs/separate/b)
files +proof_artifacts //tests/programs/separate/b |
    diff -u <(printf '%s\n' "$defaults" b.contracts b.theorem | sort) -
