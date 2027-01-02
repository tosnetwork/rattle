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


def projection(index, dispatch, iat):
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

-- Keep only the two startup words live across the intervening program.
abbrev tlsSnapshot{index} : (ℕ → ℕ) → (ℕ → ℕ) → ℕ → ℕ → ℕ → ℕ → Type 0
tlsSnapshot{index} initial current b gs raw top =
  let after = tls_mem little initial (b + {iat}) gs raw top in
  let cell = b + {iat} - 8 in
  let addr = tls_slot gs raw in
  (i : ℕ) → i < 8 →
    (current (cell + i) ≡ after (cell + i)) × (current (addr + i) ≡ after (addr + i))

-- Carry the two startup ranges across the modeled Rattle stack writes.
tlsAcross{index} : (initial before after : ℕ → ℕ) (b gs raw top lo hi : ℕ)
  → (b + sample{index}.size ≤ lo) ⊎ (hi ≤ b)
  → (tls_slot gs raw + 8 ≤ lo) ⊎ (hi ≤ tls_slot gs raw)
  → ((p : ℕ) → (p < lo) ⊎ (hi ≤ p) → after p ≡ before p)
  → tlsSnapshot{index} initial before b gs raw top
  → tlsSnapshot{index} initial after b gs raw top
tlsAcross{index} initial before after b gs raw top lo hi image slot keeps stable i valid =
  (keeps (b + {iat} - 8 + i) (omega only (image, valid)) ∙ (stable i valid).0,
   keeps (tls_slot gs raw + i) (omega only (slot, valid)) ∙ (stable i valid).1)

exitTls{index} : (initial current : ℕ → ℕ) (b gs raw top : ℕ)
  → b + sample{index}.size ≤ 2 ^ 47 → gs + 5760 ≤ 18446744073709551616
  → separate_teb sample{index} b gs → normalized raw < 64 → top < 18446744073709551616
  → tlsSnapshot{index} initial current b gs raw top
  → (readWord 8 (b + sample{index}.imports + 8) current ≡ normalized raw)
    × (readWord 8 (tls_slot gs raw) current ≡ top)
exitTls{index} initial current b gs raw top fits mapped sep small bound stable =
  let writes = commit{index} initial b gs raw top (omega only fits) mapped sep small in
  let cell : b + sample{index}.imports + 8 ≡ b + {iat} - 8 = omega in
  (rw cell (little_word (b + {iat} - 8) (normalized raw) current (omega only small)
      (λ i valid. (stable i valid).0 ∙ (writes i valid).1)),
   little_word (tls_slot gs raw) top current bound
      (λ i valid. (stable i valid).1 ∙ (writes i valid).2))
"""
