#!/usr/bin/env python3
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Observe Linux termination from a parent with its own stack."""

import resource
import signal
import subprocess
import sys


def limits():
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    resource.setrlimit(resource.RLIMIT_STACK, (1 << 20, 1 << 20))
    resource.setrlimit(resource.RLIMIT_AS, (512 << 20, 512 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (2, 3))


def check(program, depth, status, output):
    run = subprocess.run(
        [program, str(depth)],
        capture_output=True,
        check=False,
        timeout=5,
        preexec_fn=limits,
    )
    observed = (run.returncode, run.stdout, run.stderr)
    if observed != (status, output, b""):
        raise SystemExit(f"{program} at depth {depth} returned {observed!r}")


if __name__ == "__main__":
    dev, optimized = sys.argv[1:]
    for binary in (dev, optimized):
        check(binary, 8, 0, b"started\n9\n")
        check(binary, 1_000_000, -signal.SIGTRAP, b"started\n")
