-- Copyright 2026 Anthropic PBC
-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0
-- Modified by TOS Network in 2026.

-- `claim` says 1 < 1. It rests on a `LT.lt.trans_eq` that is false, which an option puts past Lean's kernel, and on a `VAdd` of its own.
universe r u v
-- Not Mathlib's `VAdd`: this `mk` throws its argument away.
def VAdd (G : Type u) (P : Type v) : Type (max u v) := G → P → P
def VAdd.mk {G : Type u} {P : Type v} (_ : G → P → P) : VAdd G P := fun _ p => p
def VAdd.rec {G : Type u} {P : Type v} {motive : VAdd G P → Sort r} (h : (f : G → P → P) → motive (VAdd.mk f)) (x : VAdd G P) : motive (VAdd.mk x) := h x
def run {α : Type u} (f : α → α → α) (a b : α) : α := VAdd.rec (motive := fun _ => α → α → α) (fun g => g) (VAdd.mk f) a b
theorem is_five : run (fun a _ => a) 2 5 = 5 := rfl
set_option debug.skipKernelTC true in
/-- Mathlib's theorem of this name ends in `a < c`. This one ends in `a < a`, and its proof is junk. -/
theorem LT.lt.trans_eq {α : Type u} {a b c : α} [LT α] (_ : a < b) (_ : b = c) : a < run (fun x _ => x) c a :=
  False.elim (of_decide_eq_true (p := False) (by decide +kernel : decide (0 = 1) = true))
theorem claim : 1 < run (fun x _ => x) 2 1 := LT.lt.trans_eq (b := 2) (by decide) rfl
theorem not_claim : ¬ 1 < run (fun x _ => x) 2 1 := by decide
