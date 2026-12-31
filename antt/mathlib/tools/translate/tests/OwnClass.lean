-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0

class VAdd (P : Type u) (V : Type v) where
  vadd : P → V → P

instance : VAdd Nat Bool := ⟨fun n step => if step then n + 1 else n⟩

theorem moved (n : Nat) : VAdd.vadd n true = n + 1 := rfl
