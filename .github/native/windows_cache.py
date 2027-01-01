# Copyright 2026 TOS Network
"""Check changed and unavailable Windows build identities in a disposable source copy."""

import os
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from cache import require, snapshot
from checker_source import DOOR, MARKER
from proofs import FIXTURES, report


def replace(path, before, after):
    text = path.read_text(encoding="utf-8")
    require(text.count(before) == 1, path)
    path.write_text(text.replace(before, after), encoding="utf-8", newline="\n")


def build(root):
    target = root / "target"
    subprocess.run(
        ["cargo", "build", "--locked", "-j4", "-p", "antt", "--bin", "antt"],
        cwd=root / "antt",
        check=True,
        env=dict(os.environ, CARGO_TARGET_DIR=str(target)),
    )
    return target / "debug/antt.exe"


def verify(root, regular):
    cache = root / "cache"
    top = FIXTURES / "libraries/incr/src/Top.antt"
    original = report(regular, cache, top)
    require(report(regular, cache, top, warm=True) == original, original)

    shutil.copytree(
        FIXTURES.parents[1], root / "antt", ignore=shutil.ignore_patterns("target")
    )
    header = "    pub fn open() -> Kernel {"
    replace(root / DOOR, header, header + f'\n        eprintln!("{MARKER}");')
    changed = build(root)
    other = report(changed, cache, top, marker=True)
    require(other.split(".bid-")[0] != original.split(".bid-")[0], other)
    require(other.split(".bid-")[1] != original.split(".bid-")[1], other)
    require(report(changed, cache, top, warm=True) == other, other)

    # Make just the Windows image read fail, without changing the installed checker.
    replace(
        root / "antt/crates/antt-elab/src/artifact.rs",
        ".open(std::env::current_exe()?)?",
        '.open(std::env::current_exe()?.join("missing"))?',
    )
    missing = build(root)
    before = snapshot(cache)
    require(before, "cache was empty")
    stamps = {report(missing, cache, top, missing=True) for _ in range(2)}
    require(len(stamps) == 2 and snapshot(cache) == before, stamps)
    print(
        "Changed checker rechecked the proof. Missing identity left the cache untouched."
    )


if __name__ == "__main__":
    require(os.name == "nt", "Windows only")
    with TemporaryDirectory() as tmp:
        verify(Path(tmp), Path(sys.argv[1]).resolve())
