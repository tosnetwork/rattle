# Copyright 2026 TOS Network
"""Materialize the experimental ARM64 reference compiler in a separate source tree."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from export import materialize

HERE = Path(__file__).resolve().parent
BASE = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
PROPOSAL = "8d3ca7598c8f52c4f62c582980a54bc3986d15f9"


def prototype(destination, *, driver=False):
    if destination.exists():
        raise FileExistsError(destination)
    with tempfile.TemporaryDirectory(dir=destination.parent) as tmp:
        env = dict(os.environ, GIT_INDEX_FILE=str(Path(tmp) / "index"))

        def git(*args, data=None):
            return subprocess.check_output(
                ["git", "-c", "core.autocrlf=false", *args],
                env=env,
                input=data,
                cwd=HERE.parents[1],
            )

        git("read-tree", "HEAD")
        extra = (
            [
                "rattle/compiler",
                "rattle/windows-arm64/Stage0.ps1",
                "rattle/windows-arm64/native/Library.ps1",
                "rattle/windows-arm64/native/library",
                "rattle/windows-arm64/stage0",
            ]
            if driver
            else []
        )
        patch = git(
            "diff",
            "--binary",
            BASE,
            PROPOSAL,
            "--",
            *extra,
            "rattle/reference/src",
            "rattle/third_party/minirust/logic/semantics/language/src/Target.antt",
            "rattle/windows-arm64/examples/stage0.rt",
            "rattle/windows-arm64/examples/answer.rt",
            "rattle/windows-arm64/Build.ps1",
            "rattle/windows-arm64/Control.ps1",
            "rattle/windows-arm64/examples/count.rt",
            "rattle/windows-arm64/frontend/main.rs",
            "rattle/windows-arm64/frontend/backend.rs",
            "rattle/windows-arm64/Tools.ps1",
            "rattle/windows-arm64/model",
            "rattle/windows-arm64/control",
            "arm64-model/arm64-mir",
            "rattle/windows-arm64/frontend/write.s",
            "rattle/windows-arm64/stage0/Emit.ps1",
            "rattle/windows-arm64/stage0/src",
            "rattle/windows-arm64/stage0/antt-project.json",
            "arm64-model/arm64",
            "arm64-model/arm64-user/src",
            "arm64-model/arm64-user/antt-project.json",
            "arm64-model/arm64-run/Image.ps1",
        )
        git("apply", "--cached", "--3way", data=patch)
        if driver:
            git(
                "apply",
                "--cached",
                "--unidiff-zero",
                data=git("show", "HEAD:tools/windows/arm-driver.patch"),
            )
        tree = git("write-tree").decode().strip()
        pins = [
            ("reference", "78f2beea78d12abdb031384e859922038929ab8c"),
            (
                "third_party/minirust/logic/semantics/language/src/Target.antt",
                "2af513446d49c01565748a2d839f6ff5dc4165c0",
            ),
        ]
        if driver:
            pins.extend(
                [
                    (
                        "windows-arm64/native/Library.ps1",
                        "3edd969409b3f7cd6f149485988b466c1ca8b9a0",
                    ),
                    (
                        "windows-arm64/native/library",
                        "fce32d5065b2c3a308c2010b6c6abd3273563ddf",
                    ),
                    ("compiler", "98d52cb975dc9996b4fc7d48974a728959f91814"),
                    (
                        "windows-arm64/stage0",
                        "6f1719d9e12a18b4dd517511552a7cbefd8428f1",
                    ),
                ]
            )
        for folder, expected in pins:
            actual = git("rev-parse", f"{tree}:rattle/{folder}").decode().strip()
            if actual != expected:
                raise ValueError(f"unexpected {folder} sources {actual}")
        print("Prototype source tree", tree)
        snapshot = Path(tmp) / "source.zip"
        git("archive", "--format=zip", "-0", "-o", snapshot, tree)
        source = Path(tmp) / "src"
        with ZipFile(snapshot) as archive:
            materialize(archive, source)
        if driver:
            stage_dns(
                source / "rattle/library/std/src/net/dns/settings.rt",
                source / "rattle/windows-arm64/native/library/Edits.ps1",
            )
            stage_driver(source / "rattle/compiler/driver/src/checked.rt")
            stage_interpreter(
                source / "rattle/compiler/interpreter/src/machine/memory.rt"
            )
        prepare_expression(source)
        prepare(source / "rattle/windows-arm64")
        source.rename(destination)


def prepare_expression(root):
    """Give the ARM64 expression proof one physical std and native library."""
    project = root / "arm64-model/arm64-mir/antt-project.json"
    config = json.loads(project.read_bytes())
    for name in ("Language", "Integers"):
        key = "Rattle" + name
        path = "logic/semantics/" + name.lower()
        if config["mounts"][key] != "../../rattle/" + path:
            raise ValueError(f"unexpected {key} mount")
        config["mounts"][key] = "../../" + path
    # The expanded export contains rattle/antt and antt. Relocate a private
    # copy so ../../../antt resolves to the same tree as the machine model.
    for name in ("integers", "ieee", "language"):
        path = Path("logic/semantics") / name
        shutil.copytree(root / "rattle" / path, root / path)
    project.write_bytes(json.dumps(config).encode())


def stage_dns(settings, edits):
    """Match the fork's Linux-only resolver before the Windows overlay removes it."""
    source = settings.read_bytes()
    if (
        hashlib.sha256(source).hexdigest()
        != "aa4f8ebafbc27120b0b7242438d616468ec7a0194ca5a5a49f977a4822f50a5b"
    ):
        raise ValueError("unexpected DNS resolver source")
    script = edits.read_bytes()
    old = b"            Ok(text) => Ok(Resolver::parse(text.as_slice())),"
    if script.count(old) != 1:
        raise ValueError("unexpected Windows DNS overlay")
    start = source.index(b"            Ok(text) => {")
    end = source.index(b"\n            Err(error)", start)
    edits.write_bytes(script.replace(old, source[start:end]))


def stage_driver(path):
    # Stage 0 supports reversing a usize range, but its SliceIterMut only
    # implements forward iteration. Keep the stop condition and span edits.
    original = path.read_bytes()
    loop = b"        for (id, arm, binding) in self.unreachable.iter_mut().rev() {\n"
    if original.count(loop) != 1:
        raise ValueError("unexpected driver expansion loop")
    path.write_bytes(
        original.replace(
            loop,
            b"        for index in (0usize..self.unreachable.len()).rev() {\n"
            b"            let (id, arm, binding) = &mut self.unreachable.as_mut_slice()[index];\n",
        )
    )


def stage_interpreter(path):
    # The reference front end rejects #[test]. Only the ten reviewed
    # unit tests at EOF are outside the compiler's production crate.
    prefix, marker, rest = path.read_bytes().partition(b"#[test]\n")
    tail = marker + rest
    if (
        hashlib.sha256(tail).hexdigest()
        != "78c3874138674a4c0634d238c9706877719d590e8acf3357510e2c211e308b1d"
    ):
        raise ValueError("unexpected interpreter test suffix")
    path.write_bytes(prefix)


def prepare(root):
    # The fixture is fixed by PROPOSAL. Encode data numerically, including
    # newlines and quotes, so the source cannot become AnTT declarations.
    # The export expands rattle/antt into a separate directory. Use the
    # same std identity as RattleReference throughout the front end.
    config = root / "stage0/antt-project.json"
    manifest = json.loads(config.read_bytes())
    if manifest["mounts"]["std"] != "../../../antt/lib":
        raise ValueError("unexpected stage0 std mount")
    manifest["mounts"]["std"] = "../../antt/lib"
    config.write_bytes(json.dumps(manifest).encode())
    demo = root / "build/demo"
    (demo / "src").mkdir(parents=True)
    mounts = {
        "WinStage0": "stage0",
        "RattleReference": "../reference",
        "RattleLanguage": "../logic/semantics/language",
        "RattleIeee": "../logic/semantics/ieee",
    }
    project = {
        "name": "StageInput",
        "mounts": {k: "../../" + v for k, v in mounts.items()},
        "native-extensions": ["nat", "char", "string"],
    }
    (demo / "antt-project.json").write_bytes(json.dumps(project).encode())

    def literal(data):
        return "(" + " ∷ ".join([*map(str, data), "[]"]) + ")"

    core = literal(b'#[lang = "copy"] pub trait Copy {}')
    app = literal((root / "examples/stage0.rt").read_bytes())
    module = f"""from WinStage0 use compile, Output
from RattleIeee.Float use binary32, binary64
from RattleReference.Prelude use [], flat_map, text, ◌∷◌
use RattleLanguage.Syntax as M
from RattleLanguage.Target use arm64_windows

pub result : Output
result = compile arm64_windows {core} ([]) ([]) ([ ([], {app}) ])
"""
    (demo / "src/Lib.antt").write_bytes(module.encode())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    parser.add_argument("--driver", action="store_true")
    args = parser.parse_args()
    prototype(args.destination.resolve(), driver=args.driver)
