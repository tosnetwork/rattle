# Copyright 2026 TOS Network
"""Verify the public cache, pinned inputs and common root lists from a replay."""

import hashlib
import json
import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check_file(path, expected):
    with path.open("rb") as stream:
        digest = hashlib.sha256()
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
        actual = digest.hexdigest()
    if actual != expected:
        raise ValueError(f"unexpected SHA-256 for {path}: {actual}")


def verify(work, cache_roots, rebuilt_roots):
    data = json.loads((HERE / "inputs.json").read_text(encoding="utf-8"))
    for name, digest in data["files"].items():
        path = HERE / name if name == "archives.sha256" else work / name
        check_file(path, digest)
    rows = (HERE / "archives.sha256").read_text(encoding="utf-8").splitlines()
    archives = {name: digest for digest, name in (line.split() for line in rows[1:])}
    present = {str(p.relative_to(work)) for p in (work / "cache").glob("*.ltar")}
    if len(archives) != 9031 or present != archives.keys():
        raise ValueError("public cache archive set differs")
    for name, digest in archives.items():
        check_file(work / name, digest)
    print(f"{len(archives)} archives and all pinned files match")
    roots = data["roots"]
    sets = {}
    tables = (HERE.parent / "tools/port/tables.sh").read_text(encoding="utf-8")
    (guard,) = re.findall(r"^roots=([0-9a-f]{64})$", tables, flags=re.MULTILINE)
    for tag, path in (("cache", cache_roots), ("three_rebuilt", rebuilt_roots)):
        expected = roots[tag]
        check_file(path, expected["sha256"])
        lines = path.read_text(encoding="utf-8").splitlines()
        sets[tag] = set(lines)
        if len(lines) != expected["lines"] or len(sets[tag]) != expected["unique"]:
            raise ValueError(f"{tag} root counts differ")
        matches = expected["sha256"] == guard
        if matches != expected["matches_guard"]:
            raise ValueError(f"{tag} guard result differs")
        print(tag, len(lines), "guard matches", matches)
    for tag, other in (("cache", "three_rebuilt"), ("three_rebuilt", "cache")):
        delta = sorted(sets[tag] - sets[other])
        if delta != roots[f"{tag}_only"]:
            raise ValueError(f"{tag} root differences changed")
        print(tag, len(delta), "exclusive names")


if __name__ == "__main__":
    if len(sys.argv) != 4:
        raise SystemExit("verify.py WORKSPACE CACHE_ROOTS REBUILT_ROOTS")
    verify(*map(Path, sys.argv[1:]))
