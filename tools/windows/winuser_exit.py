# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Replay one TerminateProcess event in the original Foundation model."""

import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from winuser import extract, project

REPLAY = """
unfoldable pub exitOf : Outcome → ℕ → Bool
exitOf (Outcome.next state) code = mayEndWith state code
exitOf _ _ = false

abbrev pub permittedExit : ℕ → ℕ → ℕ → Bool
permittedExit handle code observed =
  exitOf (run initial [ Event.start 0 Api.TerminateProcess [ Arg.num handle, Arg.num code ] ]) observed

pub observedExit : permittedExit ones64 3 3 ≡ true
unfolding exitOf model
observedExit = refl

badHandle : permittedExit 0 3 3 ≡ false
unfolding exitOf model
badHandle = refl

badStatus : permittedExit ones64 3 2 ≡ false
unfolding exitOf model
badStatus = refl
"""


def mount(stack, root, repository, data, *, growth=False):
    directory = stack.enter_context(TemporaryDirectory(dir=root.parent))
    model = Path(directory)
    project(repository, model, extract(data))
    with (model / "src/Tests.antt").open("ab") as tests:
        tests.write(REPLAY.encode())
    if growth:
        from win_call import append_growth

        append_growth(model / "src/Tests.antt")
    manifest = root / "antt-project.json"
    config = json.loads(manifest.read_text(encoding="utf-8"))
    config["mounts"]["WinUser"] = "../" + model.name
    manifest.write_text(json.dumps(config), encoding="utf-8")
    return "from WinUser.Tests use permittedExit, observedExit\n"


def observation(data, record):
    digest, status = record
    if hashlib.sha256(data).digest() != digest:
        raise ValueError("different image for exit observation")
    if type(status) is not int or not 0 <= status < 2**32:
        raise ValueError("invalid observed exit DWORD")
    return status
