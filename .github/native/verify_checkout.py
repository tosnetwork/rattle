# Copyright 2026 TOS Network
"""Compare a checkout.py report with the #99 Linux reference without transferring logs."""

import argparse
import hashlib
import json
from pathlib import Path

from revision import REV

COMMITS = {
    "48de4c498f3ba64f753fa1d5179950b56887dbd3",
    "e9bbc73a3f8eea65f51ca1dec2e3124521b8f444",
}
REFERENCE = {
    "paths": 59440,
    "links": 1281,
    "sources": 41188,
    "source_sha256": "90945080da42b95dd5e36ab5ea8c3e797370251aad97c34c4ce9ee13243334bb",
}
CURRENT = {
    "paths": 59450,
    "links": 1281,
    "sources": 41194,
    "source_sha256": "ea0ec39c723bfcea74aaac64501753d602e74ed7d2621a88ac9e3142f47247df",
}
INPUTS = "a44812fb5e4c0e6dbdee75c9dcb5a84350e56bd68b189895fb3bb1fa3556bf18"
FIXTURES = "8c17f26339d99a22e3545d542f9a74bc2f1994d99f8b58c7f99f3756a1d3fe36"


def verify(report, windows=False, fixtures=False):
    if report["commit"] == REV:
        reference = CURRENT
    elif report["commit"] in COMMITS:
        reference = REFERENCE
    else:
        raise ValueError("unrecognized revision")
    for key, expected in reference.items():
        if report[key] != expected:
            raise ValueError(f"Linux reference mismatch in {key}")
    if windows and report.get("wine_environment") is not False:
        raise ValueError("Wine environment detected or environment check missing")
    if windows and (
        not report["host"].startswith("Windows-")
        or ".windows." not in report["git"]
        or report["autocrlf"] is not True
        or report["symlinks"] is not False
    ):
        raise ValueError(
            "Git for Windows with autocrlf enabled and symlinks disabled required"
        )
    if windows or "inputs" in report:
        inputs = report.get("inputs")
        if (
            not isinstance(inputs, dict)
            or len(inputs) != 60
            or input_hash(inputs) != INPUTS
        ):
            raise ValueError("expected the 60 reference incr inputs")
    data = report["fixtures"]
    if fixtures or data:
        encoded = json.dumps(data, sort_keys=True, separators=(",", ":")).encode(
            "ascii"
        )
        if hashlib.sha256(encoded).hexdigest() != FIXTURES:
            raise ValueError("missing or changed AnTT declarations")
    return (
        "checkout and four AnTT fixtures" if data else "checkout only, no AnTT results"
    )


def input_hash(inputs):
    return hashlib.sha256(
        json.dumps(inputs, sort_keys=True).encode("ascii")
    ).hexdigest()


def verify_pair(origin, replay):
    verify(origin, windows=True)
    verify(replay, fixtures=True)
    if (
        origin["commit"] != replay["commit"]
        or not replay["host"].startswith("Linux-")
        or replay["autocrlf"] is not False
        or replay["symlinks"] is not True
        or replay["replayed_from"] != origin["host"]
        or replay["input_count"] != len(origin["inputs"])
        or replay["input_count"] != 60
        or replay["input_sha256"] != input_hash(origin["inputs"])
    ):
        raise ValueError("mismatched checkout and replay")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("report", type=Path)
    parser.add_argument("--windows", action="store_true")
    parser.add_argument("--fixtures", action="store_true")
    parser.add_argument("--linux-replay", type=Path)
    args = parser.parse_args()
    report = json.loads(args.report.read_text(encoding="utf-8"))
    coverage = verify(report, args.windows, args.fixtures)
    if args.linux_replay:
        replay = json.loads(args.linux_replay.read_text(encoding="utf-8"))
        verify_pair(report, replay)
        coverage = "Windows checkout and four fixtures replayed on Linux"
    print(report["host"], report["git"], coverage)


if __name__ == "__main__":
    main()
