-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0

theorem a_quotient (p n : Nat) (h : p ≤ n * 8) : (p + 7) / 8 ≤ n := by omega

theorem no_half (a b : Nat) (h : 2 * a = 2 * b + 1) : False := by omega

def rounded : Nat := (57 + 7) / 8

#print axioms a_quotient
#print axioms no_half
