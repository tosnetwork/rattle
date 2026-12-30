#!/usr/bin/env bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
set -euo pipefail
cd "$(dirname "$0")"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
export LC_ALL=C
ulimit -c 0
include=${LEAN_INCLUDE_DIR:-$(lean --print-prefix)/include}
cc -O2 -fPIC -Wall -Wextra -Werror -ffunction-sections -fdata-sections -isystem "$include" \
  host-descriptors-test.c confine.c maps.c timers.c -pthread -Wl,--gc-sections -o "$tmp/check"
failed=0
# --boot avoids launching the stand-in and changing the SIGCHLD handler.
for mode in yield inherited exited gone open-error pidfd-error; do
  rc=0
  "$tmp/check" --boot "$mode" 2>"$tmp/log" || rc=$?
  cat "$tmp/log"
  case "$mode" in
    open-error) expected=/dev/null ;;
    pidfd-error) expected=pidfd_open ;;
    *) if [[ $rc != 0 ]]; then failed=1; fi; continue ;;
  esac
  if [[ $rc != 125 ]] || ! grep -Fxq "x86-run: host: $expected: Too many open files" "$tmp/log"; then
    failed=1
  fi
done
exit "$failed"
