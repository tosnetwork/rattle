# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Check both output files against all ordered pairs of bytes."""

import sys
from pathlib import Path


def check(path):
    with path.open("rb") as rows:
        for a in range(256):
            for b in range(256):
                expected = f"{max(a, b)}\n".encode("ascii")
                actual = rows.readline(5)
                if actual != expected:
                    raise SystemExit(
                        f"{path} at ({a}, {b}) expected {expected!r}, got {actual!r}"
                    )
        if rows.read(1):
            raise SystemExit(f"{path} has trailing output")


if __name__ == "__main__":
    rattle, rust = sys.argv[1:]
    check(Path(rattle))
    check(Path(rust))
    print("Both programs matched all 65536 ordered pairs.")
