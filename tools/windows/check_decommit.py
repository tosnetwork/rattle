# Copyright 2026 TOS Network
"""Check partial unmap across protection boundaries on native x64 Windows."""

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
    inputs.append("decommit=../tools/windows/decommit.rt,core,std")
    images = []
    for level in LEVELS:
        image = work / f"decommit-{level}.exe"
        compile_program(
            compiler,
            image,
            inputs,
            "decommit",
            level,
            4,
            dll=Path("kernel32.dll:VirtualProtect,VirtualQuery,VirtualFree"),
        )
        images.append(image)
    check(checker, images, heap=Path("compiler/backend/runtime_windows/src/blobs.rt"))
    for image in images:
        result = subprocess.run(
            [image.resolve()], timeout=60, check=True, capture_output=True
        )
        if result.stderr or result.stdout != b"partial release passed\n":
            raise ValueError(result)
        print(image, "partial release passed for 3 and 64 pages", flush=True)


if __name__ == "__main__":
    run(Path(sys.argv[1]).resolve(strict=True))
