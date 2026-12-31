# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Build and time Rattle's Rust dialect on Linux x86-64."""

import hashlib
import os
import statistics
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEPS = {
    "core": "",
    "os": ",core",
    "access": ",core,os",
    "global": ",core",
    "alloc": ",core,global",
    "heap": ",core,access,os",
    "std": ",core,access,alloc,global,heap,os",
}
SHAPES = ("inline", "tagged", "boxed")
SIZES = (16, 256, 4096)
PERIODS = (1000001, 16, 1)


def build(out, compiler, shape, size):
    binary = out / f"{shape}{size}"
    source = binary.with_suffix(".rs")
    source.write_text(
        (HERE / "common.rs").read_text()
        + (HERE / f"{shape}.rs").read_text()
        + f"\nconst N: usize = {size};\n"
    )
    deps = [
        f"{name}={ROOT}/library/{name}/src/lib.rt{below}"
        for name, below in DEPS.items()
    ]
    subprocess.run(
        [
            compiler,
            "build",
            "-O3",
            "--no-fallback",
            "--threads",
            "2",
            "--unproved",
            "--crate-name",
            "app",
            "--library-crates",
            ",".join(DEPS),
            *deps,
            f"app={source},core,std",
            "--output",
            binary,
        ],
        check=True,
        timeout=180,
    )
    with binary.with_suffix(".asm").open("wb") as asm:
        subprocess.run(["objdump", "-d", "-Mintel", binary], stdout=asm, check=True)
    subprocess.run([binary, "0"], check=True, timeout=10)
    return binary


def expected(size, period):
    total = 1000000 * 999999 // 2
    for i in range(period, 1000001, period):
        total += size + 2 * ((i - 1) % 256)
    return f"{total}\n".encode()


def timed(binary, period, checksum):
    start = time.perf_counter_ns()
    result = subprocess.run(
        [binary, str(period)], capture_output=True, check=True, timeout=30
    )
    elapsed = time.perf_counter_ns() - start
    if result.stdout != checksum or result.stderr:
        raise ValueError((binary, period, result.stdout, result.stderr))
    return elapsed


def run(out):
    out.mkdir()
    compiler = Path(os.environ.get("RATTLE", ROOT / "build/rattle")).resolve()
    print("compiler", hashlib.sha256(compiler.read_bytes()).hexdigest())
    print("CPUs", sorted(os.sched_getaffinity(0)))
    cases = {}
    for n in SIZES:
        for shape in SHAPES:
            binary = build(out, compiler, shape, n)
            for period in PERIODS:
                cases[binary, period] = expected(n, period)
    samples = {case: [] for case in cases}
    order = list(cases)
    with (out / "times.tsv").open("w") as log:
        print("round", "binary", "period", "ns", "checksum", sep="\t", file=log)
        for i in range(10):
            for key in order if i % 2 == 0 else reversed(order):
                binary, period = key
                elapsed = timed(binary, period, cases[key])
                print(
                    i, binary.name, period, elapsed, int(cases[key]), sep="\t", file=log
                )
                if i:
                    samples[key].append(elapsed)
    print("binary period min_ms median_ms max_ms")
    for (binary, period), times in samples.items():
        stats = min(times), statistics.median(times), max(times)
        print(binary.name, period, *(round(t / 1e6, 3) for t in stats))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 bench.py NEW_DIRECTORY")
    run(Path(sys.argv[1]).resolve())
