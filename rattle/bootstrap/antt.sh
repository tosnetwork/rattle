#!/bin/bash
# Copyright 2026 Anthropic PBC
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
# Modified by TOS Network in 2026.

# Builds antt as stage 0 of ../bootstrap.sh does, and antt-core beside it, and prints their SHA-256
# sums, which build/cargo/release/SHA256SUMS keeps.

set -euo pipefail

# So that everyone's build is the same, it gets none of the caller's variables, as the image does in
# steps.sh. Cargo still reads its configuration files.
if (( $# )); then
  echo "Usage: $0" >&2
  exit 2
fi
cd "$(dirname "$0")/.."
exec env -i PATH="$PATH" HOME="$HOME" \
  ${CARGO_HOME:+"CARGO_HOME=$CARGO_HOME"} ${RUSTUP_HOME:+"RUSTUP_HOME=$RUSTUP_HOME"} \
  bash -eu -o pipefail <<'BUILD'
source bootstrap/steps.sh

# The toolchain that antt's rust-toolchain.toml names, and its musl library.
env -C ../antt rustup toolchain install --no-self-update
env -C ../antt rustup target add $musl

build_antt antt
build_antt antt-core
cd build/cargo/release
sha256sum antt antt-core | tee SHA256SUMS
BUILD
