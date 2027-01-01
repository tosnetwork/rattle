# Copyright 2026 TOS Network
"""Compare two completed corpus measurements from the same checkout."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

from corpus import LEVELS, cases


def read_report(path, target, expected):
    report = {}
    sources = {}
    libraries = set()
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if "RATTLE_CORPUS " in line:
            line = line.split("RATTLE_CORPUS ", 1)[1]
        elif not line.startswith("{"):
            continue
        row = json.loads(line)
        key = row["source"], row["level"]
        if key in report or row["target"] != target or expected.get(key) != row["name"]:
            raise ValueError((path, key))
        for field in ("inputs", "library"):
            if not re.fullmatch("[0-9a-f]{64}", row[field]):
                raise ValueError((path, key, field))
        libraries.add(row["library"])
        if (
            len(libraries) != 1
            or sources.setdefault(row["source"], row["inputs"]) != row["inputs"]
        ):
            raise ValueError(f"{path} mixes inputs across measurements at {key}")
        if row["status"] == "ran":
            if not (
                type(row["exit"]) is int
                and type(row["bytes"]) is int
                and row["bytes"] >= 0
                and re.fullmatch("[0-9a-f]{64}", row["stdout"])
            ):
                raise ValueError((path, key))
        elif row["status"] not in ("rejected", "timeout"):
            raise ValueError((path, key))
        report[key] = row
    if not expected or report.keys() != expected.keys():
        raise ValueError(f"{path} does not cover the complete corpus")
    return report


def compare(linux, windows):
    if any(linux[field] != windows[field] for field in ("inputs", "library")):
        return "different inputs"
    if "timeout" in (linux["status"], windows["status"]):
        return "timeout"
    if linux["status"] == windows["status"] == "rejected":
        return "both rejected"
    if linux["status"] == "rejected":
        return "Linux rejected"
    if windows["status"] == "rejected":
        return "Windows rejected"
    if (linux["stdout"], linux["bytes"]) != (windows["stdout"], windows["bytes"]):
        return "different stdout"
    if linux["exit"] == windows["exit"]:
        return "same"
    if (linux["exit"], windows["exit"]) in ((132, 101), (133, 0x80000003)):
        return "different termination convention"
    return "different exit"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("linux", type=Path)
    parser.add_argument("windows", type=Path)
    args = parser.parse_args()
    expected = {
        (src.as_posix(), level): name for name, src in cases() for level in LEVELS
    }
    linux = read_report(args.linux, "x86_64-linux", expected)
    windows = read_report(args.windows, "x86_64-windows", expected)
    counts = Counter()
    for key in sorted(expected):
        a, b = linux[key], windows[key]
        category = compare(a, b)
        counts[key[1], category] += 1
        if category != "same":
            print(*key, category, a.get("exit"), b.get("exit"))
    for label, n in sorted(counts.items()):
        print(*label, n)
    if any(tag != "same" for level, tag in counts) or not all(
        counts[level, "same"] for level in LEVELS
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
