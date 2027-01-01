# Copyright 2026 TOS Network
"""Validate complete paired records before reporting any performance ratios."""

import argparse
import hashlib
import json
from collections import defaultdict
from pathlib import Path
from statistics import median

from replay import CHANGES, EXPECTED, TAGS, cases, require, shape


def expected(kind, key, variant):
    if kind == "cli":
        return EXPECTED["bank"]
    if kind == "corpus":
        return "1709b1439be469727d761872bd9541e2f63647d874a36c4ba15aff0d29b32384"
    if kind == "loads":
        return EXPECTED[kind][key]
    args = dict(cases(kind))[key]
    if kind == "emit":
        text = EXPECTED["summaries"][key]
    elif kind == "expand":
        text = EXPECTED["sizes"][variant][key] * args[2]
    elif kind == "layout":
        text = shape(TAGS[key])
    else:
        size, files, exceptions, repeats = args
        # The normal slots form a progression. The short tail reuses slots
        # after the 32 long-lived ranges, separately for each register file.
        used = size - exceptions
        slots = used * (used - 1) // 2 + exceptions * (63 + exceptions) // 2
        text = repeats * sum(size * start + slots for start in [11, 27][:files])
    return hashlib.sha256(f"{text}\n".encode()).hexdigest()


def summarize(rows, rounds, label):
    change, kind, key = label
    order = ["base", change]
    outputs = {name: expected(kind, key, name) for name in order}
    times = []
    memory = []
    require(len(rows) == rounds + 4, label)
    for pos, row in enumerate(rows):
        timing = pos < rounds
        index = pos if timing else pos - rounds
        phase = "time" if timing else "rss"
        pair = row["pair"]
        require((row["phase"], row["index"]) == (phase, index), label)
        require(list(pair) == (order[::-1] if index % 2 else order), label)
        for name, item in pair.items():
            require(item["output"] == outputs[name], f"{label} {name} output")
            ns, rss, n = item["ns"], item["rss_kib"], item["samples"]
            if timing:
                require(type(ns) is int and ns > 0 and n == 0 and rss is None, label)
            else:
                require(ns is None and type(n) is int and n >= 0, label)
                require(
                    (n == 0 and rss is None)
                    or (n > 0 and type(rss) is int and rss > 0),
                    label,
                )
        if timing:
            times.append(tuple(pair[name]["ns"] for name in order))
        elif all(item["samples"] for item in pair.values()):
            memory.append(tuple(pair[name]["rss_kib"] for name in order))
    require(memory, f"{label} has no paired RSS samples")
    return {
        "before_ms": median(x for x, _ in times) / 1e6,
        "after_ms": median(y for _, y in times) / 1e6,
        "ratio": median(x / y for x, y in times),
        "wins": sum(x > y for x, y in times),
        "before_kib": median(x for x, _ in memory),
        "after_kib": median(y for _, y in memory),
        "memory_pairs": len(memory),
    }


def report(lines, rounds):
    require(rounds >= 2 and rounds % 2 == 0, "invalid pair count")
    grouped = defaultdict(list)
    for line in lines:
        row = json.loads(line)
        grouped[row["change"], row["kind"], row["key"]].append(row)
    wanted = set()
    for change in CHANGES:
        wanted.update((change, change, k) for k, _ in cases(change))
        wanted.update([(change, "corpus", "24"), (change, "cli", "bank")])
    require(
        set(grouped) == wanted, f"unexpected or missing cases: {set(grouped) ^ wanted}"
    )
    return {label: summarize(grouped[label], rounds, label) for label in sorted(wanted)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--rounds", type=int, default=8)
    args = parser.parse_args()
    with args.log.open() as stream:
        results = report(stream, args.rounds)
    print("change case before_ms after_ms ratio wins before_KiB after_KiB rss_pairs")
    for (change, kind, key), r in results.items():
        print(change, key, *(round(value, 4) for value in r.values()))
