#!/bin/bash
# Copyright 2026 Anthropic PBC
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
# Modified by TOS Network in 2026.

# Compare only stderr from failing programs. Keep Bash's own signal diagnostics out of the fixture.
set -o pipefail
for program; do
  valid=$("$program" index_valid 2>&1) || exit 1
  [[ "$valid" == 7 ]] || exit 1
  for way in add borrow divide index key radix range remove sum unwrap within zero index_empty index_wide index_write; do
    if "$program" "$way" 2>&1 >/dev/null; then
      exit 1
    fi
  done 2>/dev/null | diff "$(dirname "$0")/messages.txt" - || exit 1
done
