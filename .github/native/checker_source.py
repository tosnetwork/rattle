# Copyright 2026 TOS Network
"""Prepare a diagnostic-only judge in an isolated archive of the pinned tree."""

import hashlib
import subprocess
import sys
from pathlib import Path

from revision import REV

MARKER = "host check: alternate AnTT judge opened"
DOOR = Path("antt/kernels/judge/src/door.rs")


def prepare(repo, dest):
    dest.mkdir()
    with subprocess.Popen(
        ["git", "-C", repo, "archive", REV, "antt"], stdout=subprocess.PIPE
    ) as git:
        subprocess.run(["tar", "-xf", "-", "-C", dest], stdin=git.stdout, check=True)
        if git.wait():
            raise RuntimeError("could not extract the pinned AnTT source")
    path = dest / DOOR
    source = path.read_bytes()
    header = b"    pub fn open() -> Kernel {\n"
    if source.count(header) != 1:
        raise ValueError("unexpected kernel entry point")
    edited = source.replace(
        header, header + f'        eprintln!("{MARKER}");\n'.encode()
    )
    path.write_bytes(edited)
    print(
        REV,
        DOOR,
        hashlib.sha256(source).hexdigest(),
        hashlib.sha256(edited).hexdigest(),
    )


if __name__ == "__main__":
    prepare(Path(sys.argv[1]), Path(sys.argv[2]))
