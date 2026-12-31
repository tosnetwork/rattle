# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Compare two O3 build modes at matched loop offsets on Linux x86-64."""

import argparse
import hashlib
import os
import random
import re
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
SIZES = (1, 3, 6, 9, 12, 15, 18, 21)
DEPS = {
    "core": "",
    "os": ",core",
    "access": ",core,os",
    "global": ",core",
    "alloc": ",core,global",
    "heap": ",core,access,os",
    "std": ",core,access,alloc,global,heap,os",
}


def source(n):
    steps = "\n".join(f"    x = x.wrapping_mul(3) ^ {17 + i};" for i in range(n))
    return (HERE / "kernel.rs").read_text().replace("    // Insert steps here.", steps)


def build(args, package, out):
    def compile_step(label, *cmd, cwd=ROOT):
        before(args)
        start = time.monotonic()
        subprocess.run(cmd, cwd=cwd, check=True, stdout=sys.stderr)
        print(label, round(time.monotonic() - start, 3), "seconds", file=sys.stderr)

    bazel = ["bazel", "build", "--jobs=2", "--remote_download_outputs=toplevel"]
    compile_step(
        "libraries", *bazel, "--output_groups=code", *[f"//library/{k}" for k in DEPS]
    )
    interfaces = [
        f"{k}={(ROOT / f'bazel-bin/library/{k}/{k}.rti').resolve(strict=True)}{deps}"
        for k, deps in DEPS.items()
    ]
    labels = []
    for n in SIZES:
        folder = package / f"n{n}"
        (folder / "src").mkdir(parents=True)
        (folder / "BUILD.bazel").write_bytes((HERE / "BUILD.sample").read_bytes())
        text = source(n)
        (folder / "src/main.rs").write_text(text)
        labels.append(f"//{folder.relative_to(ROOT)}:app")
        (out / "main.rs").write_text(text)
        compile_step(
            f"unproved {n}",
            ROOT / "build/rattle",
            "build",
            "-O3",
            "--threads",
            "2",
            "--unproved",
            "--crate-name",
            "app",
            "--library-crates",
            ",".join(DEPS),
            *interfaces,
            "app=main.rs,core,std",
            "--output",
            f"plain{n}",
            cwd=out,
        )

    root = ROOT / "bazel-bin" / package.relative_to(ROOT)
    compile_step("verdicts and core", *bazel, "//library/core", *labels)
    for n in SIZES:
        exe = root / f"n{n}/app"
        saved = out / f"verdict{n}"
        saved.write_bytes(exe.read_bytes())
        saved.chmod(0o700)
    compile_step(
        "verdicts and core proofs",
        *bazel,
        "--output_groups=+proof_artifacts",
        "//library/core",
        *labels,
    )
    before(args)
    paths = subprocess.check_output(
        [
            "bazel",
            "cquery",
            "--output=files",
            "--output_groups=proof_artifacts",
            "//library/core",
        ],
        cwd=ROOT,
        text=True,
    ).splitlines()
    expected = ["core.contracts", "core.theorem", "core.typing"]
    if sorted(Path(path).name for path in paths) != expected:
        raise ValueError(f"unexpected core proof group: {paths}")
    for path in paths:
        artifact = ROOT / path
        if not artifact.stat().st_size:
            raise ValueError(f"empty {artifact}")
        print(artifact.name, artifact.stat().st_size, "bytes", file=sys.stderr)
    for n in SIZES:
        if (root / f"n{n}/app").read_bytes() != (out / f"verdict{n}").read_bytes():
            raise ValueError(
                f"executable changed when requesting proof artifacts for n={n}"
            )


def offset(path):
    asm = subprocess.check_output(
        ["objdump", "-d", "--disassemble=app::accumulate", path], text=True
    )
    start = int(re.search(r"([0-9a-f]+) <app::accumulate>:", asm)[1], 16)
    code = b"".join(
        bytes.fromhex(line.split("\t")[1])
        for line in asm.splitlines()
        if re.match(r"\s+[0-9a-f]+:\t", line)
        and int(line.split(":")[0], 16) < start + 0xB3
    )
    # Pin the measured instructions through the final overflow branch. The
    # unrolled loop jumps back to +0x3b, the scalar remainder to +0x0e.
    if (
        hashlib.sha256(code).hexdigest()
        != "7ecc26858f5de2233099f8520f0bdaf478f1191cd79a3dd3ba7fbb75be2e1f20"
    ):
        raise ValueError(f"inspect the changed instruction sequence in {path}")
    return (start + 0x3B) % 64


def before(args):
    if args.before:
        subprocess.run([args.before], check=True)


def measure(args, out):
    modes = ("plain", "verdict")
    offsets = {(m, n): offset(out / f"{m}{n}") for m in modes for n in SIZES}
    for mode in modes:
        if sorted(offsets[mode, n] for n in SIZES) != [11, 11, 27, 27, 43, 43, 59, 59]:
            raise ValueError(f"unbalanced offsets: {offsets}")
    os.sched_setaffinity(0, {args.cpu})
    rng = random.Random(311)
    samples = {}
    print("round", "mode", "n", "offset", "ms", sep="\t")
    for rep in range(25):
        order = list(offsets)
        rng.shuffle(order)
        for m, n in order:
            x = 1
            for j in range(n):
                x = ((x * 3) & 0xFFFFFFFF) ^ (17 + j)
            before(args)
            start = time.monotonic_ns()
            output = subprocess.check_output([out / f"{m}{n}"])
            ms = (time.monotonic_ns() - start) / 1e6
            if output != f"{x}\n76500001\n".encode():
                raise ValueError((m, n, output))
            pos = offsets[m, n]
            print(rep, m, n, pos, ms, sep="\t")
            if rep:
                samples.setdefault((pos, m), []).append(ms)
    for (pos, m), times in sorted(samples.items()):
        print(
            pos,
            m,
            len(times),
            round(statistics.median(times), 3),
            "ms",
            file=sys.stderr,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("cpu", type=int)
    parser.add_argument(
        "--before", type=Path, help="executable to run before each build or sample"
    )
    args = parser.parse_args()
    if args.cpu not in os.sched_getaffinity(0):
        parser.error("select an available CPU")
    with (
        tempfile.TemporaryDirectory(dir=ROOT / "tests", prefix="placement_") as temp,
        tempfile.TemporaryDirectory() as out,
    ):
        build(args, Path(temp), Path(out))
        measure(args, Path(out))
