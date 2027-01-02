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


def leaf_source(*, frames=False, stores=False):
    loaded = selected(
        "Loaded.antt",
        [26, 27, *range(93, 100)],
        "9572306f6038309d5fa37ac2f7d2ab76334c262720bf9883c0b8861c530cb3a2",
    )
    machine = selected(
        "Machine.antt",
        [
            *range(72, 75),
            *range(88, 96),
            107,
            108,
            *range(112, 119),
            134,
            135,
            141,
            142,
            *range(144, 150),
            *range(313, 317),
            319,
            320,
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
        "d34707af8a1b5d5ec84b6f436d0c5e8f9bc3f50c50beee62650c89be9ef16a8b",
    )
    imports = (
        "from std.Path use ◌∙◌, ap\nfrom WindowsMapping.Stack use StackResult, stack_final, below_limit, flip_sign"
        if frames
        else "from Prim.Native.Nat use ◌/◌\nfrom std.Logic use ◌⊎◌\nfrom WindowsMapping.Stack use Writes, stored_writes, read_back"
    )
    if stores:
        imports += (
            "\nfrom std.Logic use ◌⊎◌\nfrom WindowsMapping.Stack use stored_writes"
            if frames
            else "\nfrom std.Path use ◌∙◌"
        )
        imports += "\nfrom std.Option use Option, some, none\nfrom Prim.Native.Nat use bit_xor, bit_and\nfrom native.Bits use bit_xor_self, bit_and_self\nfrom native.Bool use eqb-eq-false_iff\nfrom std.Bool use true, false"
    return (
        """-- Copyright 2026 Anthropic PBC
-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0

from Prim.Native.Nat use ℕ, ◌*◌, ◌%◌, ◌+◌, ◌-◌, ◌<◌, ◌^◌, ◌≤◌
from native.Bool use eqb, ltb
from std.Bool use Bool, cond
from std.Path use refl, ◌≡◌
from WindowsMapping.Stack use load, stored, wrap
"""
        + imports
        + """

infix 5 if◌then◌else◌
abbrev pub if◌then◌else◌ {ℓ} : {A : Type ℓ} → Bool → A → A → A
if test then a else b = cond test a b

pub data Register : Type 0 where
  Rax : Register
  Rsp : Register
  Rbp : Register
"""
        + (
            "  Rcx : Register\n  Rsi : Register\n  R14 : Register\n  Rdi : Register\n  R8 : Register\n  R9 : Register\n  R13 : Register\n"
            if stores
            else ""
        )
        + """
abbrev register_number : Register → ℕ
register_number Rax = 0
register_number Rsp = 4
register_number Rbp = 5
"""
        + (
            "register_number Rcx = 1\nregister_number Rsi = 6\nregister_number R14 = 14\nregister_number Rdi = 7\nregister_number R8 = 8\nregister_number R9 = 9\nregister_number R13 = 13\n"
            if stores
            else ""
        )
        + """
pub data ℤ : Type 0 where
  pos : ℕ → ℤ
  negsuc : ℕ → ℤ

pub data Width : Type 0 where
  Bits8 : Width
  Bits16 : Width
  Bits32 : Width
  Bits64 : Width

pub record Address : Type 0 where
  pub base : Register
  pub offset : ℤ

pub data Source : Type 0 where
  Reg : Register → Source
  Mem : Address → Source

pub data Branch : Type 0 where
  Call : Branch

pub data Instruction : Type 0 where
  Lea : Register → Address → Instruction
  Mov : Register → Source → Instruction
  Store : Width → Address → Register → Instruction
  ZeroExtend : Register → Width → Instruction
  MovAbs : Register → ℕ → Instruction
  Relative : Branch → ℕ → Instruction
  Ret : Instruction

"""
        + loaded
        + "\n"
        + machine
        + "\n"
        + (HERE / ("mapping/Frame.antt" if frames else "mapping/Leaf.antt")).read_text(
            encoding="utf-8"
        )
        + ((HERE / "mapping/Decode.antt").read_text(encoding="utf-8") if frames else "")
        + (
            (HERE / "mapping/StoreStep.antt").read_text(encoding="utf-8")
            if stores
            else ""
        )
    )
