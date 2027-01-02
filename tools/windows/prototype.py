# Copyright 2026 TOS Network
"""Materialize the pinned experimental compiler in a separate source tree."""

import argparse
import os
import subprocess
import tempfile
from pathlib import Path
from zipfile import ZipFile

from build_runtime import build
from export import materialize

HERE = Path(__file__).resolve().parent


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
        # Read committed blobs so checkout line endings cannot alter the port.
        git(
            "apply",
            "--cached",
            "--unidiff-zero",
            data=git("show", "HEAD:tools/windows/port.patch"),
        )
        additions = git("ls-tree", "-rz", "HEAD:tools/windows/port")
        for entry in additions.rstrip(b"\0").split(b"\0"):
            metadata, path = entry.split(b"\t", 1)
            if not metadata.startswith(b"100644 blob ") or not path.startswith(
                (b"rattle/compiler/", b"rattle/library/")
            ):
                raise ValueError(f"unexpected port entry {entry!r}")
            if git("ls-files", "-z", "--", path.decode("ascii")):
                raise ValueError(f"port would replace {path!r}")
        git("update-index", "-z", "--index-info", data=additions)
        tree = git("write-tree").decode().strip()
        for folder, expected in [
            ("compiler", "8549fe76cf28fcfc06d65dd99761b54042740887"),
            ("library", "9f82d224020db9bc65a0cae4225c4d5d786cb7d4"),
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
        build(source)
        source.rename(destination)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("destination", type=Path)
    prototype(parser.parse_args().destination.resolve())
