# Copyright 2026 TOS Network
"""Check runtime frame lookup, partial unmap and deferred stack release on native x64 Windows."""

import os
import subprocess
import sys
from pathlib import Path

from bootstrap import LEVELS, LIBRARIES, ROOT, compile_program, graph
from check_mapping import check


def run(checker):
    if os.name != "nt":
        raise SystemExit("Windows required")
    os.chdir(ROOT)
    work = Path("build/windows-native")
    compiler = (work / "stage3.exe").resolve(strict=True)
    inputs = [
        f"{key}={','.join([path.as_posix(), *deps])}"
        for key, path, deps in graph(work)
        if key in LIBRARIES.split(",")
    ]
    images = {}
    for crate, functions, expected in (
        (
            "frame_lookup",
            "GetModuleHandleW,RtlLookupFunctionEntry",
            b"runtime frame lookup passed\n",
        ),
        (
            "decommit",
            "VirtualProtect,VirtualQuery,VirtualFree",
            b"partial release passed\n",
        ),
        (
            "stack_exit",
            "GetCurrentThreadId,OpenThread,WaitForSingleObject,CloseHandle,VirtualQuery",
            b"worker stack released\n",
        ),
    ):
        source = f"{crate}=../tools/windows/{crate}.rt,core,std"
        for level in LEVELS:
            image = work / f"{crate}-{level}.exe"
            compile_program(
                compiler,
                image,
                [*inputs, source],
                crate,
                level,
                4,
                dll=Path(f"kernel32.dll:{functions}"),
            )
            images[image] = expected
    check(
        checker,
        list(images),
        heap=Path("compiler/backend/runtime_windows/src/blobs.rt"),
    )
    for image, expected in images.items():
        result = subprocess.run(
            [image.resolve()], timeout=60, check=True, capture_output=True
        )
        if result.stderr or result.stdout != expected:
            raise ValueError(result)
        print(image, expected.decode().strip(), flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(strict=True))
