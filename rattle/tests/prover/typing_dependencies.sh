#!/bin/bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

source "$(dirname "$0")/steps.sh"
library=core,global
step logic core "${logic[@]}"
logic+=(--checked-logic "$work/core.logic")

# The return type of middle::make belongs to leaf, which the caller never names.
echo '#![total] pub struct Token(pub u8);' > "$work/leaf.rt"
echo '#![total]
pub fn make() -> leaf::Token { leaf::Token(7) }
pub fn take(t: leaf::Token) -> u8 { let leaf::Token(n) = t; n }' > "$work/middle.rt"
echo '#![total] pub fn read() -> u8 { middle::take(middle::make()) }' > "$work/caller.rt"

interfaces=()
contracts=()
for name in leaf middle caller; do
  step interface "$name" "${interfaces[@]}" "$work/$name.rt"
  step contracts "$name" "${logic[@]}" "${interfaces[@]}" "${contracts[@]}" "$work/$name.rt"
  contracts+=(--contracts "$work/$name.contracts")
  if [[ $name == caller ]]; then
    step theorem caller "${logic[@]}" "${interfaces[@]}" "${contracts[@]}" "$work/caller.rt"
  fi
  interfaces+=(--interface "$work/$name.interface")
done

check() {
  step typing caller "${logic[@]}" "$@" "$work/caller.theorem"
}

for pair in 'leaf middle' 'middle leaf'; do
  read -r missing kept <<< "$pair"
  if ! fails check --contracts "$work/$kept.contracts" ||
     ! grep -Fq -- "\`--contracts\` in this step for \`$missing\`" "$work/errors" ||
     grep -Eq 'split a large function|step limit|compiler bug' "$work/errors"; then
    cat "$work/errors"
    exit 1
  fi
  [[ ! -e "$work/caller.typing" ]]
done
check --contracts "$work/leaf.contracts" --contracts "$work/middle.contracts"
[[ -s "$work/caller.typing" ]]
