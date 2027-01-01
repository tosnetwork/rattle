# Copyright 2026 TOS Network
"""Replay programs whose program_test command supplies a scratch directory."""

import argparse
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from corpus import LEVELS, NAMES, prepare
from projects import inputs

CASES = (
    "io/extensions",
    "io/threads",
    "paths/attributes",
    "paths/copies",
    "paths/empty",
    "paths/flags",
    "paths/listing",
    "paths/long",
    "paths/to_end",
    "paths/tree",
)


def replay(compiler, libs, target, root, name):
    src = Path("tests/library") / (name + ".rt")
    args, metadata, folder = inputs(src, False, root)
    expected = (folder / metadata["output"]).read_bytes()
    failures = []
    for level, flag in LEVELS.items():
        exe = root / f"{level}.exe"
        subprocess.run(
            [
                compiler,
                "build",
                "--unproved",
                flag,
                "--threads",
                "4",
                "--target",
                target,
                "--output",
                exe,
                "--library-crates",
                NAMES,
                *libs,
                *args,
            ],
            stdin=subprocess.DEVNULL,
            timeout=180,
            check=True,
        )
        work = root / level
        work.mkdir()
        if os.name == "nt":
            cmd = [exe.resolve(), str(work.resolve())]
        else:
            cmd = [
                "bwrap",
                "--unshare-all",
                "--die-with-parent",
                "--new-session",
                "--dev",
                "/dev",
                "--proc",
                "/proc",
                "--tmpfs",
                "/tmp",
                "--dir",
                "/work",
                "--chdir",
                "/work",
                "--ro-bind",
                exe.resolve(),
                "/app",
                "--clearenv",
                "/app",
                "/work",
            ]
        run = subprocess.run(
            cmd,
            cwd=work,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=60,
            check=False,
        )
        if run.returncode != metadata.get("status", 0) or run.stdout != expected:
            diff = next(
                (
                    i
                    for i, (a, b) in enumerate(zip(expected, run.stdout, strict=False))
                    if a != b
                ),
                min(len(expected), len(run.stdout)),
            )
            error = re.search(rb"Os \{ code: (-?[0-9]{1,10}),", run.stderr)
            failures.append((name, level))
            print(
                name,
                level,
                "exit",
                run.returncode,
                "first differing byte",
                diff,
                "length",
                len(run.stdout),
                "expected",
                len(expected),
                "errno",
                int(error[1]) if error else None,
                flush=True,
            )
        else:
            print(name, level, "matched", flush=True)
    return failures


def run(compiler):
    target = "x86_64-windows" if os.name == "nt" else "x86_64-linux"
    failures = []
    with TemporaryDirectory(dir="build") as td:
        libs = prepare(compiler, Path(td), target)
        for name in CASES:
            with TemporaryDirectory(dir=td) as work:
                failures.extend(replay(compiler, libs, target, Path(work), name))
    if failures:
        raise SystemExit(f"Directory fixtures failed: {failures}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    run(parser.parse_args().compiler.resolve(strict=True))
