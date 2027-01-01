# Copyright 2026 TOS Network
"""Run the native MSVC x64 caller and callee fixtures after bootstrap."""

import os
import platform
import subprocess
import sys
from pathlib import Path

from acceptance import reject
from bootstrap import LIBRARIES, ROOT, compile_program, graph

SOURCE = Path(__file__).resolve().parent / "abi"


def check_pair(compiler, folder, libs):
    source = SOURCE / "src/main.rt"
    crate = f"abi={source.as_posix()},core,std"
    dll = folder / "calls.dll"
    for opt in (False, True):
        image = folder / ("optimized.exe" if opt else "baseline.exe")
        compile_program(compiler, image, [*libs, crate], "abi", opt, 4, dll=dll)
        result = subprocess.check_output([image.resolve()], timeout=60)
        if result != b"mixed arguments and aggregate callbacks passed\n":
            raise ValueError(f"unexpected ABI output {result!r}")
    failed = folder / "missing.exe"
    reject(
        compiler,
        [
            "build",
            "--unproved",
            "--target",
            "x86_64-windows",
            "--threads",
            "4",
            "--crate-name",
            "abi",
            "--output",
            failed.as_posix(),
            "--library-crates",
            LIBRARIES,
            "--dll",
            "calls.dll:mixed,invoke",
            *libs,
            crate,
        ],
        "the program calls `transform`, and no `--dll` has it",
        failed,
        preserve=False,
    )


def run():
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit("requires native x64 Windows")
    os.chdir(ROOT)
    work = Path("build/windows-native")
    compiler = (work / "stage3.exe").resolve(strict=True)
    libs = [
        f"{key}={','.join([path.as_posix(), *deps])}"
        for key, path, deps in graph(work)
        if key in LIBRARIES.split(",")
    ]
    for language, flag in [("c", "/TC"), ("cpp", "/TP")]:
        folder = work / language
        folder.mkdir()
        subprocess.run(
            [
                "cl.exe",
                "/nologo",
                flag,
                "/O2",
                "/W4",
                "/WX",
                "/LD",
                SOURCE / "calls.c",
                "/Fecalls.dll",
            ],
            cwd=folder,
            check=True,
        )
        check_pair(compiler, folder, libs)
        print("MSVC", language, "baseline and O3 passed", flush=True)


if __name__ == "__main__":
    run()
