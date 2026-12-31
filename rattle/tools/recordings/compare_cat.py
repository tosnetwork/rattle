#!/usr/bin/env python3
# Copyright 2026 TOS Network
"""Compare two fresh executions with the retained calls in the cat example."""

import argparse
import hashlib
import os
import shutil
import subprocess
import tempfile
from contextlib import nullcontext
from pathlib import Path

from recordings import parse_keep, parse_run

EXAMPLE = Path(__file__).resolve().parent / "bench/cat"
KEEP = parse_keep("read:0,write:1")
CASES = {"empty": b"", "small": b"hello\n", "full": b"hi"}


def describe(binary):
    print(binary, hashlib.sha256(binary.read_bytes()).hexdigest())


def capture(binary, case, data, trace):
    with (
        open("/dev/full", "wb")
        if case == "full"
        else nullcontext(subprocess.PIPE) as output
    ):
        result = subprocess.run(
            ["strace", "-xx", "-s", "200000", "-o", trace, "--", binary],
            input=data,
            stdout=output,
            stderr=subprocess.PIPE,
            env={"LC_ALL": "C", "PATH": os.defpath},
            timeout=30,
            check=False,
        )
    run = parse_run(trace.read_text(), KEEP)
    if run.status != result.returncode:
        raise SystemExit(f"{binary} {case}: process and recording disagree on exit")
    if case != "full" and result.stdout != data:
        raise SystemExit(f"{binary} {case}: unexpected pipe output {result.stdout!r}")
    print(
        f"{case} {binary}: exit {run.status}, kept {len(run.calls)}, "
        f"dropped {dict(sorted(run.dropped.items()))}, stderr {len(result.stderr)} bytes"
    )
    return run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="built Rattle cat executable")
    args = parser.parse_args()
    original = shutil.which("cat", path=os.defpath)
    if not original:
        raise SystemExit("cat not found")
    binaries = (Path(original).resolve(), args.binary.resolve(strict=True))
    if binaries[0].samefile(binaries[1]):
        raise SystemExit("supply the Rattle executable, not the original")
    for binary in binaries:
        describe(binary)
    with tempfile.TemporaryDirectory() as work:
        for case, data in CASES.items():
            fixture = EXAMPLE / "runs" / (case + ".strace")
            expected = parse_run(fixture.read_text(), KEEP)
            for index, binary in enumerate(binaries):
                actual = capture(
                    binary, case, data, Path(work) / f"{case}-{index}.strace"
                )
                if (actual.calls, actual.status) != (expected.calls, expected.status):
                    raise SystemExit(
                        f"{case} {binary}: expected {expected.calls!r} and exit "
                        f"{expected.status}, got {actual.calls!r} and exit {actual.status}"
                    )
            print(f"{case}: matched {expected.calls!r}")


if __name__ == "__main__":
    main()
