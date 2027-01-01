# Copyright 2026 TOS Network
"""Run the native MSVC x64 caller and callee fixtures after bootstrap."""

import argparse
import os
import platform
import subprocess
import sys
from pathlib import Path

from acceptance import reject
from bootstrap import LEVELS, LIBRARIES, ROOT, compile_program, graph
from check_mapping import check

SOURCE = Path(__file__).resolve().parent / "abi"


def check_pair(compiler, folder, libs):
    source = SOURCE / "src/main.rt"
    crate = f"abi={source.as_posix()},core,std"
    dll = folder / "calls.dll"
    for level in LEVELS:
        image = folder / f"{level}.exe"
        compile_program(compiler, image, [*libs, crate], "abi", level, 4, dll=dll)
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


def check_frames(checker, work):
    images = [
        work / language / f"{level}.exe"
        for language in ("c", "cpp")
        for level in LEVELS
    ]
    check(checker, images, ffi=True)
    subprocess.run(
        [
            sys.executable,
            "-B",
            "-m",
            "unittest",
            "test_mapping.MappingTests.test_ffi_frames",
            "-v",
        ],
        cwd=SOURCE.parent,
        env=dict(
            os.environ,
            MAPPING_ANTT=str(checker),
            MAPPING_ABI_IMAGE=str((work / "c/baseline.exe").resolve(strict=True)),
        ),
        check=True,
    )


def run(checker):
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
        print("MSVC", language, "dev, baseline and O3 passed", flush=True)

    check_frames(checker, work)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--antt", required=True, type=Path)
    run(parser.parse_args().antt.resolve(strict=True))
