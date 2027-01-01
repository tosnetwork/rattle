# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Decode the ordered EAX checks up to exit_group in the pinned dispatch."""

from struct import unpack_from


def comparisons(data, dispatch):
    pos = dispatch + 179
    end = dispatch + 320
    rows = []
    while pos < end:
        if data[pos : pos + 2] == b"\x83\xf8":
            number = unpack_from("<b", data, pos + 2)[0] % (1 << 32)
            pos += 3
        elif data[pos] == 0x3D:
            number = unpack_from("<I", data, pos + 1)[0]
            pos += 5
        else:
            raise ValueError("unexpected dispatch comparison")
        if data[pos : pos + 2] != b"\x0f\x84":
            raise ValueError("unexpected dispatch branch")
        pos += 6
        dest = pos + unpack_from("<i", data, pos - 4)[0]
        if not dispatch <= dest < len(data):
            raise ValueError("unexpected dispatch target")
        rows.append((number, dest))
    if pos != end or len(rows) != 15:
        raise ValueError("unexpected dispatch extent")
    return rows


def route(data, index, call, dispatch, iat, main, back, baseline, *, observed=None):
    branch = str(dispatch + 320)
    for n, target in reversed(comparisons(data, dispatch)):
        branch = f"cond (eqb eax {n}) {target} ({branch})"
    selector = unpack_from("<I", data, call + 9)[0]
    handle = unpack_from("<i", data, dispatch + 1599)[0] % (1 << 64)
    slot = unpack_from("<i", data, dispatch + 1606)[0]
    if baseline:
        args = f"m s bp (b + {call + 5}) (b + {main + 31}) baselineImmediate{index}"
        parameters = "(m : ℕ → ℕ) (s bp : ℕ)"
        premise = f"StackResult {args}"
        result = f"stack_output {args}"
        proof = f"stack_read_result {args} ran ∙ baselineValue{index}"
    else:
        value = unpack_from("<I", data, main + 1)[0]
        args = f"s b {call} {back} {main} {value}"
        parameters = "(s : Core)"
        premise = f"Fetched {args}"
        result = f"leaf_output {args}"
        proof = f"fetched_output {args} ran"
    ending = evidence = ""
    if observed is not None:
        ending = f"\n    × (permittedExit {handle} (({result}) % 4294967296) {observed} ≡ true)"
        evidence = ", rw code observedExit"
    return f"""
abbrev exitBranch{index} : ℕ → ℕ
exitBranch{index} eax = {branch}

exitChoice{index} : exitBranch{index} {selector} ≡ {dispatch + 1594}
exitChoice{index} = refl

exitWord{index} : (image replacement : ℕ → ℕ)
  → readWord 8 {iat + slot} (resolve sample{index} image replacement) ≡ readWord 8 448 replacement
unfolding resolve
exitWord{index} image replacement =
  load_cong 8 448 {iat + slot} replacement (resolve sample{index} image replacement) same
  where
    same : (i : ℕ) → i < 8
      → resolve sample{index} image replacement ({iat + slot} + i) % 256 ≡ replacement (448 + i) % 256
    same i bound =
      let off : {iat + slot} + i - sample{index}.imports ≡ 448 + i = omega in
      rw ((ltb-eq-false_iff ({iat + slot} + i) sample{index}.imports).1 omega, off) refl

exitRequest{index} : (b : ℕ) {parameters} (image replacement : ℕ → ℕ)
  → {premise}
  → b + sample{index}.size ≤ 18446744073709551616
  → (exitBranch{index} {selector} ≡ {dispatch + 1594})
    × (b + sample{index}.imports + 16 + {slot} ≡ b + {iat + 432})
    × (b + {iat + slot + 8} ≤ 18446744073709551616)
    × (readWord 8 {iat + slot} (resolve sample{index} image replacement) ≡ readWord 8 448 replacement)
    × ({handle} + 1 ≡ 18446744073709551616)
    × (({result}) % 4294967296 ≡ contractExpected){ending}
exitRequest{index} b {"m s bp" if baseline else "s"} image replacement ran fits =
  let code : {result} ≡ 3 = {proof} in
  (exitChoice{index}, omega, omega, exitWord{index} image replacement, omega, rw code refl{evidence})
"""
