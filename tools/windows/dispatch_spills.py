# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Check the dispatcher's register saves and their effect on image memory."""


def saves():
    # Register numbers use the x86 encoding. Values 16..21 denote XMM0..5.
    for k, reg in enumerate((11, 7, 6, 2, 8, 9, 10, 3, 5, 12, 13, 14, 15)):
        offset = 96 + 8 * k
        width = 1 if offset < 128 else 4
        prefix = 0x4C if reg >= 8 else 0x48
        modrm = (0x44 if width == 1 else 0x84) + 8 * (reg % 8)
        yield (
            reg,
            offset,
            8,
            bytes((prefix, 0x89, modrm, 0x24)) + offset.to_bytes(width, "little"),
        )
    for k in range(6):
        offset = 208 + 16 * k
        op = bytes((0xF3, 0x0F, 0x7F, 0x84 + 8 * k, 0x24))
        yield 16 + k, offset, 16, op + offset.to_bytes(4, "little")


def projection(data, index, dispatch, slot):
    layout = f"sample{index}"
    pc = dispatch + 29
    memory = keeps = ""
    inputs, outputs, evidence = [], [], []
    for k, (reg, offset, width, code) in enumerate(saves()):
        for byte in code:
            evidence.append(f"read{k} {pc} omega omega ∙ h{len(inputs)}")
            inputs.append(f"(file {pc} ≡ {data[pc]})")
            outputs.append(f"(m{k} (b + {pc}) ≡ {byte})")
            pc += 1
        args = f"{width} (sp + {offset}) (regs {reg}) m{k}"
        memory += f"  let m{k + 1} = stored {args} in\n"
        keeps += f"""  let keep{k + 1} : (p : ℕ) → (p < sp) ⊎ (sp + 448 ≤ p) → m{k + 1} p ≡ m0 p =
        λ p outside. (stored_writes {args}).keeps p omega ∙ keep{k} p outside in
  let read{k + 1} : (i : ℕ) → {layout}.text ≤ i → i < {layout}.writable
        → m{k + 1} (b + i) ≡ file i =
        λ i lo hi. keep{k + 1} (b + i) omega ∙ read0 i lo hi in
"""
    if pc != dispatch + 175 or k + 1 != 19:
        raise ValueError("unexpected x64 spill extent")
    names = ", ".join(f"h{i}" for i in range(len(inputs)))
    sep = "\n    × "
    proofs = ",\n   ".join(evidence)
    return f"""
abbrev spillFile{index} : (ℕ → ℕ) → Type 0
spillFile{index} file = {sep.join(inputs)}

abbrev afterSaves{index} : (ℕ → ℕ) → ℕ → (ℕ → ℕ) → ℕ → ℕ
afterSaves{index} m0 sp regs =
{memory}  m19

abbrev spillTrace{index} : (ℕ → ℕ) → (ℕ → ℕ) → ℕ → ℕ → (ℕ → ℕ) → Type 0
spillTrace{index} m0 file b sp regs =
{memory}    ((p : ℕ) → (p < sp) ⊎ (sp + 448 ≤ p) → m19 p ≡ m0 p)
    × ((i : ℕ) → {layout}.text ≤ i → i < {layout}.writable → m19 (b + i) ≡ file i)
    × (readWord 8 (b + {slot}) m19 ≡ readWord 8 (b + {slot}) m0)
    × {sep.join(outputs)}

spillRun{index} : (m0 file : ℕ → ℕ) (b sp : ℕ) (regs : ℕ → ℕ)
  → (b + {layout}.size ≤ sp) ⊎ (sp + 448 ≤ b)
  → ((i : ℕ) → {layout}.text ≤ i → i < {layout}.writable → m0 (b + i) ≡ file i)
  → spillFile{index} file → spillTrace{index} m0 file b sp regs
spillRun{index} m0 file b sp regs separate read0 ({names}) =
{memory}  let keep0 : (p : ℕ) → (p < sp) ⊎ (sp + 448 ≤ p) → m0 p ≡ m0 p =
        λ p outside. refl in
{keeps}  let slot = load_cong 8 (b + {slot}) (b + {slot}) m0 m19
        (λ i inside. ap (λ v. v % 256) (keep19 (b + {slot} + i) omega)) in
  (keep19, read19, slot,
   {proofs})
"""
