# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Project the x86 assembler semantics onto the return fixture's instructions."""

import hashlib

from stack_memory import ASSEMBLER, HERE


def selected(file, rows, digest):
    lines = (
        (ASSEMBLER / "specs" / file)
        .read_text(encoding="utf-8")
        .splitlines(keepends=True)
    )
    if len(lines) < max(rows):
        raise ValueError(f"review changed instruction semantics in {file}")
    text = "".join(lines[i - 1] for i in rows)
    if hashlib.sha256(text.encode()).hexdigest() != digest:
        raise ValueError(f"review changed instruction semantics in {file}")
    return text


def leaf_source():
    loaded = selected(
        "Loaded.antt",
        [26, 27, *range(93, 100)],
        "9572306f6038309d5fa37ac2f7d2ab76334c262720bf9883c0b8861c530cb3a2",
    )
    machine = selected(
        "Machine.antt",
        [
            107,
            108,
            *range(112, 119),
            134,
            135,
            141,
            142,
            313,
            315,
            368,
            371,
            393,
            396,
            399,
            400,
            422,
            435,
            436,
            439,
            442,
        ],
        "7ca0d6ce81216f5c3f844c34d1d749eb7caaa7ef9e80c9d212eac36e6c3a3f0d",
    )
    return (
        """-- Copyright 2026 Anthropic PBC
-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0

from Prim.Native.Nat use ℕ, ◌%◌, ◌/◌, ◌+◌, ◌-◌, ◌<◌, ◌^◌, ◌≤◌
from native.Bool use eqb, ltb
from std.Bool use Bool, cond
from std.Logic use ◌⊎◌
from std.Path use refl, ◌≡◌
from WindowsMapping.Stack use Writes, load, stored, stored_writes, read_back

infix 5 if◌then◌else◌
abbrev pub if◌then◌else◌ {ℓ} : {A : Type ℓ} → Bool → A → A → A
if test then a else b = cond test a b

pub data Register : Type 0 where
  Rax : Register
  Rsp : Register

abbrev register_number : Register → ℕ
register_number Rax = 0
register_number Rsp = 4

pub data Branch : Type 0 where
  Call : Branch

pub data Instruction : Type 0 where
  MovAbs : Register → ℕ → Instruction
  Relative : Branch → ℕ → Instruction
  Ret : Instruction

"""
        + loaded
        + "\n"
        + machine
        + "\n"
        + (HERE / "mapping/Leaf.antt").read_text(encoding="utf-8")
    )
