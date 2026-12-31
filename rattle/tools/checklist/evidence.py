# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Check one dated checklist entry against Rattle test artifacts."""

import argparse
import re
from datetime import date
from pathlib import Path

# compiler/cli/rattle/src/testing.rt, list_of
ENTRY = re.compile(r"([0-9a-f]{16}) (\S+)(?: (ignored|panics (?:[0-9a-f]{2})*))?")


def check(manifest: str, report: str, test_name: str, achieved_at: str) -> None:
    try:
        if date.fromisoformat(achieved_at).isoformat() != achieved_at:
            raise ValueError
    except ValueError:
        raise ValueError("achieved_at must be a calendar date in YYYY-MM-DD") from None

    ids = set()
    tests = {}
    for number, line in enumerate(manifest.removesuffix("\n").split("\n"), 1):
        match = ENTRY.fullmatch(line)
        if not match:
            raise ValueError(f"invalid manifest line {number}")
        ident, name, expectation = match.groups()
        if ident in ids or name in tests:
            raise ValueError(f"duplicate test id or name on line {number}")
        ids.add(ident)
        tests[name] = expectation != "ignored"

    if not tests.get(test_name):
        raise ValueError("test_name must exactly match a non-ignored test")

    # run_tests.sh preserves manifest order, including ignored entries.
    expected = [
        ("ok      " if active else "ignored ") + name for name, active in tests.items()
    ]
    expected.append(f"{sum(tests.values())} passed, 0 failed")
    if report != "\n".join(expected) + "\n":
        raise ValueError("expected a complete passing report for this manifest")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("test_name")
    parser.add_argument("achieved_at")
    args = parser.parse_args()
    try:
        check(
            args.manifest.read_bytes().decode(),
            args.report.read_bytes().decode(),
            args.test_name,
            args.achieved_at,
        )
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
