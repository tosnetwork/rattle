# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Compare the return fixtures on Windows with ELF output of the same compiler."""

import hashlib
import subprocess
import sys
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory

from bootstrap import LEVELS

# Qubitpage 31a6c67d5a, rattle/tests/windows/proof/same_code.py
DIGEST = "d0078a32d7d22cc350dcb93e9bcf6e83cc4aabed9a8c49b6616083a6cc1b91a2"
MATCHED = {"dev": 129, "baseline": 132, "O3": 130}
SYSTEM = "_start _map_pages _unmap_pages _spawn _wait _wake _panic _remap_pages"


def comparator(path):
    source = path.read_bytes().replace(b"\r\n", b"\n")
    if hashlib.sha256(source).hexdigest() != DIGEST:
        raise ValueError("unexpected same_code.py digest")
    return source


def compare(source, elf, image, mode):
    # Run the exact bytes checked above, with an isolated interpreter.
    result = subprocess.run(
        [sys.executable, "-I", "-", elf, image],
        input=source,
        stdout=subprocess.PIPE,
        timeout=120,
        check=True,
    )
    report = result.stdout.decode("utf-8").splitlines()
    print(*report, sep="\n", flush=True)
    matched = MATCHED[mode]
    if (
        len(report) != 5
        or not report[0].startswith(f"SAME: {matched} functions of {matched + 8},")
        or report[1].rstrip() != "the same code, which calls the system layer: 0:"
        or report[3] != "the system layer, which is another: 8: " + SYSTEM
        or report[4].rstrip() != "DIFFERENT: 0:"
    ):
        raise ValueError("unexpected linked comparison categories")


def reject_mutation(source, elf, image, mode):
    data = bytearray(image.read_bytes())
    opt = unpack_from("<I", data, 60)[0] + 24
    text = unpack_from("<I", data, opt + 240 + 40 + 12)[0]
    # Baseline calls get from main. The leaf modes inline its result.
    offset = text + (96 + 27 if mode == "baseline" else 1)
    data[offset] ^= 1
    changed = elf.with_suffix(".mutated.exe")
    changed.write_bytes(data)
    try:
        compare(source, elf, changed, mode)
    except subprocess.CalledProcessError as error:
        count = 2 if mode == "O3" else 1
        diagnostic = f"DIFFERENT: {count}: entry::main (".encode()
        if error.returncode != 1 or diagnostic not in error.stdout:
            raise
        print("Rejected linked mutation", mode, flush=True)
        return
    raise ValueError("accepted a changed main")


def check(compiler, directory, script):
    source = comparator(script)
    with TemporaryDirectory(dir=directory) as temp:
        work = Path(temp)
        for mode in LEVELS:
            image = directory / (mode + ".exe")
            args = image.with_suffix(".args").read_text(encoding="utf-8").splitlines()
            target = args.index("--target") + 1
            output = args.index("--output") + 1
            if args[target] != "x86_64-windows" or Path(args[output]) != image:
                raise ValueError("unexpected Windows response file")
            elf = work / (mode + ".elf")
            args[target] = "x86_64-linux"
            args[output] = elf.as_posix()
            response = elf.with_suffix(".args")
            response.write_bytes(("\n".join(args) + "\n").encode())
            subprocess.run(
                [compiler, "@" + response.as_posix()], check=True, timeout=180
            )
            print(mode, hashlib.sha256(image.read_bytes()).hexdigest(), flush=True)
            compare(source, elf, image, mode)
            reject_mutation(source, elf, image, mode)


if __name__ == "__main__":
    check(*map(Path, sys.argv[1:]))
