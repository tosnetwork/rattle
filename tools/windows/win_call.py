# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Mount the reviewed Foundation models for conditional x64 exit checks."""

import hashlib
import json
import shutil
from pathlib import Path


def materialize(source, target):
    source = source.resolve()
    # Git for Windows can check out the XED and Lean links as files containing their target.
    for file in sorted(source.rglob("*")):
        if file.suffix not in (".antt", ".json"):
            continue
        dest = target / file.relative_to(source)
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = file.read_bytes()
        if data.startswith(b"../") and b"\n" not in data:
            resolved = (file.parent / data.decode("utf-8")).resolve()
            if not any(
                resolved.is_relative_to(source.parents[1] / "third_party" / name)
                for name in ("xed", "lean4")
            ):
                raise ValueError(file)
            data = resolved.read_bytes()
        dest.write_bytes(data.replace(b"\r\n", b"\n"))


def mount(foundation, output):
    for path in (
        "win-model/win-call/antt",
        "win-model/win-load/antt",
        "win-model/win-user/antt",
        "x86-model/x86/antt",
    ):
        materialize(foundation / path, output / path)
    digest = hashlib.sha256()
    for file in sorted(
        (
            f
            for folder in ("win-model", "x86-model")
            for f in (output / folder).rglob("*")
        ),
        key=lambda p: p.as_posix(),
    ):
        if file.is_file():
            digest.update(file.relative_to(output).as_posix().encode() + b"\0")
            digest.update(hashlib.sha256(file.read_bytes()).digest())
    print("Foundation input digest", digest.hexdigest())
    if (
        digest.hexdigest()
        != "ac1a65b80fc73067f556aca3c06a4ed0152eb989951ca42ee968c9313e91a81a"
    ):
        raise ValueError("Use the reviewed Foundation inputs at 7648dfaa94")
    project = output / "antt-project.json"
    mapping = json.loads(project.read_bytes())
    # With observations, use the same pinned WinUser library for Starts and replay.
    user = mapping["mounts"].get("WinUser", "win-model/win-user/antt")
    for subdir in (
        "win-model/win-call",
        "win-model/win-load",
        "win-model/win-user",
        "x86-model/x86",
    ):
        manifest = output / subdir / "antt/antt-project.json"
        config = json.loads(manifest.read_bytes())
        config["mounts"].update(
            std="../../../../../../antt/lib", native="../../../../../../antt/lib/native"
        )
        if subdir == "win-model/win-call":
            config["mounts"]["WinUser"] = "../../../" + user
        manifest.write_text(json.dumps(config), encoding="utf-8")
    mapping["mounts"].update(
        WinLoad="win-model/win-load/antt",
        WinCall="win-model/win-call/antt",
        WinUser=user,
        X86="x86-model/x86/antt",
    )
    project.write_text(json.dumps(mapping), encoding="utf-8")
    shutil.copyfile(
        Path(__file__).parent / "mapping/ExitBridge.antt",
        output / "src/ExitBridge.antt",
    )
    if user == "win-model/win-user/antt":
        append_growth(output / user / "WinUser/Tests.antt")
    from win_load import IMPORTS

    shutil.copyfile(
        Path(__file__).parent / "mapping/LoadBridge.antt",
        output / "src/LoadBridge.antt",
    )
    return (
        IMPORTS
        + "mod ExitBridge\nfrom WindowsMapping.ExitBridge use Bound, bind, WriteBound, writeBind, relativeBytes, FailureExit, failureExit\n"
        + "from WinCall.Machine use bytesAt\n"
        + "from WinUser.Tests use growAllowed, growReuse, growNoMemory, growNoRelease, growInterior, growMisaligned, diagnosticAllowed, diagnosticAbsent, diagnosticInvalid, diagnosticFull, diagnosticPartial, diagnosticFailed, diagnosticExcess, diagnosticWrongExit\n"
        + "from WinUser.Tests use failedGrowth, releaseDiagnostic, allocationDiagnostic, missingDiagnostic, partialDiagnostic, interiorDiagnostic, wrongDiagnostic\n"
    )


def append_growth(tests):
    """Extend only the disposable copy of the pinned replay module."""
    replay = Path(__file__).parent / "mapping/GrowReplay.antt"
    with tests.open("ab") as stream:
        stream.write(b"\n" + replay.read_bytes())
