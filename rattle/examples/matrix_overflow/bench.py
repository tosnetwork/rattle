# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Compare checked and explicitly wrapping Rust-dialect matrix loops."""

import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
CHECKED = "c[i * N + j] += x * b[k * N + j];"
WRAP = "c[i * N + j] = c[i * N + j].wrapping_add(x.wrapping_mul(b[k * N + j]));"


def build(out, name, text):
    binary = out / name
    src = binary.with_suffix(".rs")
    src.write_text(text)
    lib = ROOT / "library"
    compiler = Path(os.environ.get("RATTLE", ROOT / "build/rattle")).resolve()
    subprocess.run(
        [
            compiler,
            "build",
            "-O3",
            "--threads",
            "2",
            "--no-fallback",
            "--unproved",
            "--crate-name",
            "app",
            "--library-crates",
            "core,os,access,global,alloc,heap,std",
            f"core={lib}/core/src/lib.rt",
            f"os={lib}/os/src/lib.rt,core",
            f"access={lib}/access/src/lib.rt,core,os",
            f"global={lib}/global/src/lib.rt,core",
            f"alloc={lib}/alloc/src/lib.rt,core,global",
            f"heap={lib}/heap/src/lib.rt,core,access,os",
            f"std={lib}/std/src/lib.rt,core,access,alloc,global,heap,os",
            f"app={src},core,std",
            "--output",
            binary,
        ],
        check=True,
        timeout=180,
    )
    with binary.with_suffix(".asm").open("wb") as asm:
        subprocess.run(
            ["objdump", "-Mintel", "-d", "--disassemble=app::multiply", binary],
            check=True,
            stdout=asm,
        )
    return binary


def values(binary, mode):
    return list(
        map(int, subprocess.check_output([binary, str(mode)], timeout=10).splitlines())
    )


def run(out):
    out.mkdir()
    text = (HERE / "matrix.rs").read_text()
    if text.count(CHECKED) != 1:
        raise ValueError("expected one checked update")
    checked = build(out, "checked", text)
    wrap = build(out, "wrap", text.replace(CHECKED, WRAP))
    n = 128
    expected = [
        sum(((i * n + k) % 97 - 48) * ((k * n + j) % 89 - 44) for k in range(n))
        for i in range(n)
        for j in range(n)
    ]
    for binary in (checked, wrap):
        if values(binary, 0) != expected:
            raise ValueError((binary, "bounded product"))
    for mode, operation, value in [(2, "multiply", -2), (3, "add", 2147483647)]:
        result = subprocess.run(
            [checked, str(mode)], check=False, capture_output=True, timeout=10, cwd=out
        )
        if (
            not result.returncode
            or f"attempt to {operation} with overflow".encode() not in result.stderr
        ):
            raise ValueError((mode, result.returncode, result.stderr))
        print(operation, result.returncode)
        boundary = [0] * (n * n)
        boundary[n - 1] = value
        if values(wrap, mode) != boundary:
            raise ValueError((mode, "wrapping result"))
    checksum = [sum(expected) * 32]
    samples = {checked: [], wrap: []}
    for i in range(10):
        for binary in samples if i % 2 == 0 else reversed(samples):
            start = time.perf_counter_ns()
            actual = values(binary, 1)
            ms = (time.perf_counter_ns() - start) / 1e6
            if actual != checksum:
                raise ValueError((binary, actual))
            if i:
                samples[binary].append(ms)
    for binary, times in samples.items():
        print(
            binary.name, checksum[0], min(times), statistics.median(times), max(times)
        )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 bench.py NEW_DIRECTORY")
    run(Path(sys.argv[1]).resolve())
