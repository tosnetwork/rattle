# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Reuse the assembler's little-endian memory operations and proofs verbatim."""

import hashlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
ASSEMBLER = HERE.parents[1] / "rattle/compiler/backend/x86/assembler"


def excerpt(path, first, last, digest):
    text = (ASSEMBLER / path).read_text(encoding="utf-8")
    part = "".join(text.splitlines(keepends=True)[first - 1 : last])
    if hashlib.sha256(part.encode()).hexdigest() != digest:
        raise ValueError(f"review the changed memory model in {path}")
    return part


def stack_source():
    machine = excerpt(
        "specs/Machine.antt",
        78,
        86,
        "8064a2f7c3ff068050ad6f0bb39457f6e4b353026b43d186b85f87de669ca8ce",
    )
    lemmas = excerpt(
        "lemmas/Bytes.antt",
        13,
        66,
        "1cc8636ff53d7dd2ebfd76305772ea35f631a4544fe1eacac21a4dc9f4b9e42d",
    )
    return (
        """-- Copyright 2026 Anthropic PBC
-- Copyright 2026 TOS Network
-- SPDX-License-Identifier: Apache-2.0

from Prim.Native.Nat use suc, zero, ℕ, ◌%◌, ◌*◌, ◌+◌, ◌-◌, ◌/◌, ◌<◌, ◌^◌, ◌≤◌
from native.Bool use eqb
from native.Nat use div-add-mod, div-div-eq-div-mul, mul_assoc, pow-succ'
from std.Bool use cond
from std.Logic use ◌⊎◌
from std.Path use ap, refl, ◌∙◌, ◌≡◌

"""
        + machine
        + "\n"
        + lemmas
        + (HERE / "mapping/Stack.antt").read_text(encoding="utf-8")
    )
