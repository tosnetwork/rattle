# Copyright 2026 TOS Network
"""Materialize the pinned experimental compiler in a separate source tree."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from export import materialize

HERE = Path(__file__).resolve().parent
BASE = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
PROPOSAL = "5cb489f86809b923fb2d2fa3ad480b9d547190c9"


def prototype(destination):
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
        patch = git(
            "diff",
            "--binary",
            BASE,
            PROPOSAL,
            "--",
            "NOTICE",
            "rattle/compiler",
            "rattle/library",
            "rattle/tests/windows/everyday",
            "rattle/tests/windows/soak",
            ":(exclude)rattle/compiler/cli/src/arguments.rt",
            ":(exclude)rattle/compiler/backend/**/asm/**",
        )
        git("apply", "--cached", "--3way", data=patch)
        for path in ["arguments.patch", "command.patch"]:
            git(
                "apply",
                "--cached",
                "--unidiff-zero",
                data=git("show", f"HEAD:tools/windows/{path}"),
            )
        tree = git("write-tree").decode().strip()
        for folder, expected in [
            ("compiler", "92ecabb947182b32b4ba3bc2821e2e323524a5b1"),
            ("library", "94716a815b3d08def9a8badefef6b9a463b7af6b"),
        ]:
            actual = git("rev-parse", f"{tree}:rattle/{folder}").decode().strip()
            if actual != expected:
                raise ValueError(f"unexpected {folder} sources {actual}")
        print("Prototype source tree", tree)
        snapshot = Path(tmp) / "source.zip"
        git("archive", "--format=zip", "-0", "-o", snapshot, tree)
        source = Path(tmp) / "src"
        with ZipFile(snapshot) as archive:
            materialize(archive, source)
        source.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    prototype(parser.parse_args().destination.resolve())
