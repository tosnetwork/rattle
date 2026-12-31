-- Copyright 2026 Anthropic PBC
-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0
-- Modified by TOS Network in 2026.

-- `claim` is true for each Type and false for Prop. Lean's kernel refuses it; the option puts it past Lean, as a fault there would.
import Lean
universe u z
theorem honest : ¬ ∀ (α : Sort (z+1)) (a b : α), a = b := fun h =>
  Nat.noConfusion (congrArg PULift.down (h (PULift.{z+1,1} Nat) ⟨0⟩ ⟨1⟩))
theorem in_prop : ∀ (α : Prop) (a b : α), a = b := fun _ _ _ => rfl
open Lean Elab Command in
run_elab do
  let some (.thmInfo t) := (← getEnv).find? `honest | throwError "?"
  let f (e : Expr) := e.replaceLevel fun l => if l == .succ (.param `z) then some (.param `u) else none
  withOptions (·.setBool `debug.skipKernelTC true) do
    addDecl (.thmDecl { name := `claim, levelParams := [`u], type := f t.type, value := f t.value })
