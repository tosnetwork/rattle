# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Run from the Rattle module root after building both programs."""

import statistics
import subprocess
import time
from pathlib import Path

ROOT = Path("bazel-bin/examples/worker_waits")


def measure(name, *args):
    path = ROOT / name / name
    start = time.perf_counter_ns()
    subprocess.run([path, *args], timeout=10, check=True, stdout=subprocess.PIPE)
    return time.perf_counter_ns() - start


def main():
    measure("worker", "probe")
    samples = {"joins": [], "worker": []}
    for name in samples:
        measure(name)
    for i in range(8):
        for name in samples if i % 2 == 0 else reversed(samples):
            samples[name].append(measure(name))
    for name, times in samples.items():
        print(name, times, "ns, median", statistics.median(times) / 1e6, "ms")


if __name__ == "__main__":
    main()
