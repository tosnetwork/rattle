# Copyright 2026 TOS Network
"""Replay explicit Rattle allocation calls in the extended WinUser model."""

import os
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from bootstrap import LEVELS, LIBRARIES, ROOT, compile_program, graph
from heap_cases import CASES
from winuser import HERE, extract, project


def observations(data):
    probes = []
    for (_, size, flags), line in zip(CASES, data.splitlines(), strict=True):
        match = re.fullmatch(rb"([0-9]+) ([0-9]+) ([0-9]+) ([0-9]+)", line)
        if not match:
            raise ValueError(line)
        length, kind, base, result = map(int, match.groups())
        if (
            (length, kind) != (size, flags)
            or not 0 < base <= 2**64 - size
            or base % 65536
            or not 0 < result < 2**32
        ):
            raise ValueError(line)
        probes.append((base, result))
    return probes


def verify(repository, checker, args, output):
    probes = observations(output)
    with TemporaryDirectory(dir=HERE) as td:
        root = Path(td)
        project(repository, root, args, heap=probes)
        subprocess.run(
            [checker, "check", "-j", "3", "--no-cache", "src"], cwd=root, check=True
        )


def run(checker):
    if os.name != "nt":
        raise SystemExit("Windows required")
    repository = Path.cwd()
    os.chdir(ROOT)
    work = Path("build/windows-native")
    compiler = (work / "stage3.exe").resolve(strict=True)
    inputs = [
        f"{key}={','.join([path.as_posix(), *deps])}"
        for key, path, deps in graph(work)
        if key in LIBRARIES.split(",")
    ]
    inputs.append("heap_api=../tools/windows/heap_api.rt,core,std")
    for level in LEVELS:
        image = work / f"heap-api-{level}.exe"
        compile_program(
            compiler,
            image,
            inputs,
            "heap_api",
            level,
            4,
            dll=Path("kernel32.dll:VirtualAlloc,VirtualFree"),
        )
        args = extract(image.read_bytes(), heap_api=True)
        result = subprocess.run(
            [image.resolve()], check=True, capture_output=True, timeout=60
        )
        if result.stderr:
            raise ValueError(result.stderr)
        verify(repository, checker, args, result.stdout)
        print(level, "extended WinUser accepted five Rattle API probes", flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(strict=True))
