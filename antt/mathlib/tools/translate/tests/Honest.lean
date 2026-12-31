-- Copyright 2026 Anthropic PBC
-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0
-- Modified by TOS Network in 2026.

-- All of these are to pass.
universe u v
inductive Tree (α : Type) | leaf | node (l : Tree α) (x : α) (r : Tree α)
def Tree.size {α} : Tree α → Nat | leaf => 0 | node l _ r => l.size + 1 + r.size
def Tree.flip {α} : Tree α → Tree α | leaf => leaf | node l x r => node r.flip x l.flip
theorem flip_size {α} (t : Tree α) : t.flip.size = t.size := by
  induction t with
  | leaf => rfl
  | node l x r hl hr => simp [Tree.flip, Tree.size, hl, hr]; omega
inductive Rose | node (kids : List Rose)
def g (a b : Nat) : Nat := if h : b = 0 then a else g b (a % b)
termination_by b
decreasing_by exact Nat.mod_lt _ (Nat.pos_of_ne_zero h)
theorem g_zero (a : Nat) : g a 0 = a := by unfold g; simp
mutual
inductive Ev : Nat → Prop | z : Ev 0 | s : Od n → Ev (n+1)
inductive Od : Nat → Prop | s : Ev n → Od (n+1)
end
theorem ev_two : Ev 2 := .s (.s .z)
theorem str : "ab" ++ "c" = "abc" := by decide
theorem bits : 6 &&& 3 = 2 := rfl
theorem bv : (5 : BitVec 8) + 251 = 0 := by decide
theorem em' (p : Prop) : p ∨ ¬p := Classical.em p
theorem same_self {α : Sort u} (a : α) : a = a := rfl
theorem trans' {α : Sort u} {a b c : α} (h : a = b) (k : b = c) : a = c := h ▸ k
theorem fun_ext' {α : Sort u} {β : Sort v} {f g : α → β} (h : ∀ x, f x = g x) : f = g := funext h
theorem ex_elim {α : Sort u} {p : α → Prop} {b : Prop} (h : ∃ x, p x) (k : ∀ x, p x → b) : b := h.elim k
theorem pprod {α : Sort u} {β : Sort v} (x : PProd α β) : PProd.mk x.1 x.2 = x := rfl
theorem uses : same_self True.intro = rfl := rfl
theorem cast_self {α : Sort u} (h : α = α) (a : α) : cast h a = a := rfl
-- The report has files of these names.
theorem axioms : 1 = 1 := rfl
theorem eps_exists : 2 = 2 := rfl
