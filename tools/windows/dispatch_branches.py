# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Project the fixed CMP EAX / JE sequence on mapped x64 text."""


def projection(data, index, dispatch):
    def byte(i):
        return f"(mem (b + {i}))"

    def dword(i):
        return f"({byte(i)} + 256 * ({byte(i + 1)} + 256 * ({byte(i + 2)} + 256 * {byte(i + 3)})))"

    inputs, steps, claims, proofs = [], [], [], []
    pc = dispatch + 179
    for k in range(15):
        if k < 12:
            valid = f"eqb {byte(pc)} 131 && eqb {byte(pc + 1)} 248"
            v = byte(pc + 2)
            immediate = f"cond (ltb {v} 128) {v} ({v} + 4294967040)"
            jump = pc + 3
        else:
            valid = f"eqb {byte(pc)} 61"
            immediate = dword(pc + 1)
            jump = pc + 5
        end = jump + 6
        # All JE displacements in this prefix are forward rel32 values.
        step = f"exitStep{index}At{k}"
        steps.append(f"""
abbrev {step} : (ℕ → ℕ) → ℕ → ℕ → Bool × Bool × ℕ
{step} mem b eax =
  let disp = {dword(jump + 2)} in
  let valid = {valid} &&
    eqb {byte(jump)} 15 && eqb {byte(jump + 1)} 132 && ltb disp 2147483648 in
  let taken = eqb eax ({immediate}) in
  (valid, taken, cond taken ({end} + disp) {end})
""")
        taken = "true" if k == 14 else "false"
        successor = dispatch + 1594 if k == 14 else end
        claims.append(f"({step} mem b eax ≡ (true, {taken}, {successor}))")
        reads = []
        for i in range(pc, end):
            reads.append(f"read {i} omega omega ∙ h{len(inputs)}")
            inputs.append(f"(file {i} ≡ {data[i]})")
        proofs.append(f"rw ({', '.join(reads)}, selector) refl")
        pc = end
    if pc != dispatch + 320:
        raise ValueError("unexpected exit path extent")
    names = ", ".join(f"h{i}" for i in range(len(inputs)))
    sep = "\n    × "
    evidence = ",\n   ".join(proofs)
    return f"""
{"".join(steps)}
abbrev branchFile{index} : (ℕ → ℕ) → Type 0
branchFile{index} file = {sep.join(inputs)}

abbrev branchTrace{index} : (ℕ → ℕ) → ℕ → ℕ → Type 0
branchTrace{index} mem b eax = {sep.join(claims)}

exitChoice{index} : (mem file : ℕ → ℕ) (b eax : ℕ)
  → ((i : ℕ) → sample{index}.text ≤ i → i < sample{index}.writable → mem (b + i) ≡ file i)
  → branchFile{index} file → eax ≡ 231 → branchTrace{index} mem b eax
exitChoice{index} mem file b eax read ({names}) selector =
  ({evidence})
"""
