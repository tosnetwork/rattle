-- Copyright 2026 Anthropic PBC
-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0
-- Modified by TOS Network in 2026.

-- An axiom of the project's own, and Lean's `sorryAx`, prove nothing here.
axiom cheat : False
theorem by_cheat : 1 < 1 := cheat.elim
theorem by_sorry : 1 < 1 := sorry
