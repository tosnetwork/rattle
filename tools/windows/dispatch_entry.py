# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Project the dispatch entry and import LEA from the post-return snapshot."""

# The RIP displacement depends on the linked program. Restrict it to the
# forward form emitted by this linker. All other operands are fixed here.
FIXED = {
    -7: bytes.fromhex("488d0d"),  # LEA RCX,[RIP+disp32]
    0: bytes.fromhex(
        "4989e3 4889cc 488b4908"  # save RSP, use cell as RSP, load TLS index
        "65488b0ccd80140000"  # MOV RCX,GS:[RCX*8+0x1480]
        "4887e1 4881ecc0010000"  # XCHG RSP,RCX and SUB RSP,448
    ),
    175: bytes.fromhex("4c8d7910"),  # LEA R15,[RCX+16]
}


def sites(dispatch):
    return [*range(dispatch - 7, dispatch + 29), *range(dispatch + 175, dispatch + 179)]


def projection(index, dispatch):
    checks = " &&\n    ".join(
        f"eqb (mem (b + {dispatch + start + k})) {value}"
        for start, block in FIXED.items()
        for k, value in enumerate(block)
    )
    return f"""
abbrev dispatchSetup{index} : (ℕ → ℕ) → ℕ → Bool × ℕ
dispatchSetup{index} mem b =
  let disp = mem (b + {dispatch - 4}) + 256 * (mem (b + {dispatch - 3})
    + 256 * (mem (b + {dispatch - 2}) + 256 * mem (b + {dispatch - 1}))) in
  let valid = ltb disp 2147483648 &&
    {checks} in
  let cell = b + ({dispatch} + disp) in
  (valid, cell)

abbrev dispatchFrame{index} : (ℕ → ℕ) → ℕ → ℕ → ℕ × ℕ
dispatchFrame{index} mem gs cell =
  let tls = readWord 8 (cell + 8) mem in
  let top = readWord 8 (gs + 5248 + 8 * tls) mem in
  let before : ℕ × ℕ = (cell, top) in
  let swapped : ℕ × ℕ = (before.1, before.0) in
  (swapped.0 - 448, swapped.1 + 16)

dispatchStack{index} : (mem : ℕ → ℕ) (gs cell : ℕ)
  → (tls top : ℕ) → tls < 64 → gs + 5760 ≤ 18446744073709551616
  → 448 ≤ top → readWord 8 (cell + 8) mem ≡ tls
  → readWord 8 (gs + 5248 + 8 * tls) mem ≡ top
  → (gs + 5248 + 8 * tls + 8 ≤ 18446744073709551616)
    × ((dispatchFrame{index} mem gs cell).0 + 448 ≡ top)
dispatchStack{index} mem gs cell tls top small fits room slot stack =
  let addr = ap (λ i. gs + 5248 + 8 * i) slot in
  let loaded = ap (λ a. readWord 8 a mem) addr ∙ stack in
  let enough : top - 448 + 448 ≡ top = omega in
  (omega, ap (λ w. (w - 448) + 448) loaded ∙ enough)

-- Use the same aligned top as tls_stack. The first 64 bytes belong to
-- the thread block, followed downwards by the frame and CALL slot.
exitStack{index} : (blocks sp b size : ℕ)
  → 32 < blocks → 16 * blocks < 18446744073709551616
  → (b + size + 520 ≤ 16 * blocks) ⊎ (16 * blocks ≤ b)
  → sp + 448 ≡ 16 * blocks - 64
  → (8 ≤ sp) × (sp % 16 ≡ 0) × (sp + 448 ≤ 18446744073709551616)
    × ((b + size ≤ sp - 8) ⊎ (sp + 448 ≤ b))
exitStack{index} blocks sp b size room bound apart frame =
  (omega, omega, omega, omega)
"""
