#!/usr/bin/env bash
# Copyright 2026 Anthropic PBC
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
# Modified by TOS Network in 2026.

# run.sh WORK: translates and checks the small Lean files here. What is false must not pass, and what is true must.
# It takes a minute and needs Lean 4.35.0 and antt's programs on PATH, but not Mathlib. ANTT is antt's folder (default: the one around this library).
set -euo pipefail
[ $# -eq 1 ] || { sed -n '/^# run.sh/,/^# It/s/^# //p' "$0" >&2; exit 2; }
here=$(cd "$(dirname "$0")" && pwd); tr=$here/..; tools=$tr/..; ANTT=${ANTT:-$tools/../..}
mkdir -p "$1"; work=$(cd "$1" && pwd)
[ -z "$(ls -A "$work")" ] || [ -e "$work/.translate-tests" ] || { echo "WORK must be empty, or the folder of an earlier run: $work" >&2; exit 2; }
touch "$work/.translate-tests"; mkdir -p "$work/lean"; ulimit -s hard
LEAN_SYSROOT=$(lean --print-prefix); lean=$LEAN_SYSROOT/bin/lean
export LEAN_SYSROOT LEAN_PATH=$work/lean
PATH=$ANTT/target/release:$PATH
(cd "$tr/lean" && "$lean" -c "$work/lean/Dump.c" Dump.lean && "${lean}c" -O2 -o "$work/lean/dump" "$work/lean/Dump.c" dump.c)
cargo build --release --offline --quiet --manifest-path "$tr/Cargo.toml" --target-dir "$work/target"
rm -rf "$work/base"; cp -rL "$tr/base" "$work/base"
(cd "$work/base" && "$lean" -o "$work/lean/TrOv.olean" TrOv.lean); "$work/lean/dump" "$work/overrides.dump" -a TrOv > /dev/null
failed=0
# expect VERDICT TEXT FILE NAME...: VERDICT is passed or refused, and TEXT is in the output.
expect() {
  local want=$1 text=$2 file=$3 got=refused; shift 3
  local out=$work/$file-$1.log w=$work/$file-$1
  rm -rf "$w"; mkdir -p "$w/out"
  (cd "$here" && "$lean" -o "$work/lean/$file.olean" "$file.lean") > "$out" 2>&1
  "$work/lean/dump" "$w/lean.dump" -i "$file" $(printf -- '-r %s ' "$@") >> "$out" 2>&1
  if TR_OV=$work/overrides.dump "$work/target/release/tr" run "$w/lean.dump" "$w/out" "$work/base" "$@" >> "$out" 2>&1 \
    && python3 "$tools/check.py" "$w" "$ANTT" "$@" >> "$out" 2>&1; then got=passed; fi
  if [ $got = "$want" ] && grep -qF -- "$text" "$out"; then echo "ok: $file $* $got"; else echo "WRONG: $file $* $got; it should be $want, with: $text ($out)"; failed=1; fi
}
expect refused 'VAdd: not the constant that the translator was written for' OwnClass moved
expect refused 'VAdd: not the constant that the translator was written for' OwnName claim
expect refused 'not proved: claim@u' AtProp claim
expect passed 'PASSED' AtProp honest in_prop
expect passed 'PASSED' OwnRecOn use
expect refused 'not proved: by_cheat' Cheat by_cheat
expect refused 'not proved: by_sorry' Cheat by_sorry
expect passed 'fun_ext'"'"'@v' Honest flip_size g_zero ev_two str bits bv "em'" same_self "trans'" "fun_ext'" ex_elim pprod cast_self uses axioms eps_exists
[ $failed = 0 ] && echo "all as they should be"
exit $failed
