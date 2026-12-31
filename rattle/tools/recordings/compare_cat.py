#!/usr/bin/env python3
# Copyright 2026 TOS Network
"""Compare two fresh executions with the retained calls in the cat example."""

import argparse
import hashlib
import os
import shutil
import signal
import subprocess
import tempfile
from contextlib import ExitStack, nullcontext, suppress
from pathlib import Path

from recordings import parse_keep, parse_run

EXAMPLE = Path(__file__).resolve().parent / "bench/cat"
KEEP = parse_keep("read:0,write:1")
CASES = {"empty": b"", "small": b"hello\n", "full": b"hi"}


def describe(binary):
    print(binary, hashlib.sha256(binary.read_bytes()).hexdigest())


def capture(binary, case, data, trace, *, timeout=30):
    # A signal during Popen must wait until we know which group to stop.
    pending = None
    running = False

    def interrupt(signum, _frame):
        nonlocal pending
        if pending is None:
            pending = signum
            if running:
                raise SystemExit(128 + signum)

    with (
        open("/dev/full", "wb")
        if case == "full"
        else nullcontext(subprocess.PIPE) as output,
        ExitStack() as stack,
    ):
        for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
            previous = signal.signal(sig, interrupt)
            stack.callback(signal.signal, sig, previous)
        process = stack.enter_context(
            subprocess.Popen(
                ["strace", "-xx", "-s", "200000", "-o", trace, "--", binary],
                stdin=subprocess.PIPE,
                stdout=output,
                stderr=subprocess.PIPE,
                env={"LC_ALL": "C", "PATH": os.defpath},
                start_new_session=True,
            )
        )
        try:
            running = True
            if pending is not None:
                raise SystemExit(128 + pending)
            stdout, stderr = process.communicate(data, timeout=timeout)
        except BaseException:
            running = False
            # The tracer and its tracee may both hold the output pipes open.
            with suppress(ProcessLookupError):
                os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            raise
    run = parse_run(trace.read_text(), KEEP)
    if run.status != process.returncode:
        raise SystemExit(f"{binary} {case}: process and recording disagree on exit")
    if case != "full" and stdout != data:
        raise SystemExit(f"{binary} {case}: unexpected pipe output {stdout!r}")
    print(
        f"{case} {binary}: exit {run.status}, kept {len(run.calls)}, "
        f"dropped {dict(sorted(run.dropped.items()))}, stderr {len(stderr)} bytes"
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
