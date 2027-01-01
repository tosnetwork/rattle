# Copyright 2026 TOS Network
"""Compare native ARM64 bootstrap artifacts and report reproducible SHA256s."""

import argparse
import hashlib
from pathlib import Path

CHUNK = 1024 * 1024


def compare(left, right):
    digest = hashlib.sha256()
    offset = 0
    with left.open("rb") as first, right.open("rb") as second:
        while True:
            a, b = first.read(CHUNK), second.read(CHUNK)
            if a != b:
                i = next(
                    (i for i, (x, y) in enumerate(zip(a, b)) if x != y),
                    min(len(a), len(b)),
                )
                raise ValueError(f"{left} and {right} differ at byte {offset + i}")
            if not a:
                return digest.hexdigest()
            digest.update(a)
            offset += len(a)


def generations(first, second):
    def inventory(root):
        return {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_file()}

    names = inventory(first)
    if names != inventory(second):
        raise ValueError("different ARM64 generation file names")
    for name, count in (("rattle_build", 42), ("rattle_arm64", 38)):
        units = {
            p for p in names if Path(p).parent == Path(name) and p.endswith(".mir")
        }
        if len(units) != count or f"{name}.exe" not in names:
            raise ValueError(f"unexpected generation contents for {name}")
    if len(names) != 82:
        raise ValueError("expected 80 MIR files and two executables")
    return {name: compare(first / name, second / name) for name in sorted(names)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--generations", action="store_true")
    parser.add_argument("first", type=Path)
    parser.add_argument("second", type=Path)
    args = parser.parse_args()
    if args.generations:
        for name, checksum in generations(args.first, args.second).items():
            print(f"{checksum}  {name}")
    else:
        print(f"{compare(args.first, args.second)}  {args.second.name}")
