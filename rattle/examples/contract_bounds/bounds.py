# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Review one small Rattle example. The compiler still checks the source."""

import re
import sys
from pathlib import Path

NAME = r"[a-z][a-z0-9_]*"
NUMBER = r"[0-9]{1,10}"
PARAM = rf"{NAME}: u32"
HEADER = re.compile(rf"pub fn ({NAME})\(({PARAM}(?:, {PARAM})*)\) -> u32")
CLAUSE = re.compile(
    rf"requires(?: {NAME})? \{{ ({NAME}|{NUMBER}) (<|≤) ({NAME}|{NUMBER}) \}}"
)
UNKNOWN = (2, "inconclusive: outside the supported example syntax")


def review(source):
    lines = [
        (i, line.strip())
        for i, line in enumerate(source.split("\n"), 1)
        if line.strip() and not line.lstrip().startswith("//")
    ]
    if len(lines) < 8:
        return UNKNOWN
    if [s for _, s in lines[:2]] != ['#![targets("x86_64-linux")]', "#[total]"]:
        return UNKNOWN
    header = HEADER.fullmatch(lines[2][1])
    if not header:
        return UNKNOWN
    function, params = header.groups()
    names = [p.split(":")[0] for p in params.split(", ")]
    if len(set(names)) != len(names):
        return UNKNOWN
    post, opening, value, closing, main = (s for _, s in lines[-5:])
    if (
        not re.fullmatch(rf"ensures \{{ result ≡ {NUMBER} \}}", post)
        or not re.fullmatch(NUMBER, value)
        or (opening, closing, main) != ("{", "}", "fn main() {}")
    ):
        return UNKNOWN

    # Each endpoint carries the line responsible for it, or the type bound.
    low = {name: (0, "u32 minimum") for name in names}
    high = {name: (2**32 - 1, "u32 maximum") for name in names}
    for number, text in lines[3:-5]:
        clause = CLAUSE.fullmatch(text)
        if not clause:
            return UNKNOWN
        left, op, right = clause.groups()
        origin = f"line {number} ({text})"
        if left.isdecimal() and right in low:
            limit = int(left) + (op == "<")
            if limit > low[right][0]:
                low[right] = limit, origin
        elif right.isdecimal() and left in high:
            limit = int(right) - (op == "<")
            if limit < high[left][0]:
                high[left] = limit, origin
        else:
            return UNKNOWN

    for name in names:
        if low[name][0] > high[name][0]:
            return 1, (
                f"{function}: empty domain for {name}: "
                f"{low[name][1]} conflicts with {high[name][1]}"
            )
    witness = ", ".join(f"{name} = {low[name][0]}" for name in names)
    return 0, f"{function}: admissible input: {witness}"


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("usage: python3 bounds.py FILE.rt", file=sys.stderr)
        sys.exit(2)
    try:
        source = Path(sys.argv[1]).read_text(encoding="utf-8")
    except (OSError, UnicodeError) as error:
        print(error, file=sys.stderr)
        sys.exit(2)
    code, message = review(source)
    print(message)
    sys.exit(code)
