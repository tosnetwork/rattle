#!/bin/bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

# Compare the graph walker with a depth-first walk using the single-crate reader.
# Capture the arguments to step without running a compiler.
set -euo pipefail
cd "$(dirname "$0")/.."
source bootstrap/steps.sh

work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
step() { printf '%s\0' "$@" >&3; }

for target in compiler/cli/bootstrap compiler/cli/rattle; do
  crates "$target" > "$work/order"
  while read -r crate; do
    echo "$crate"
    dependencies "$crate" | sed 's/^/ /'
    if [[ $target == compiler/cli/rattle ]]; then
      optimize_crate stub 'output with space' "$crate" -O3 --profile compiler/cli/rattle/profile.txt
    fi
  done < "$work/order" > "$work/edges" 3> "$work/arguments"
  python3 - "$work" "$target" <<'PY'
from pathlib import Path
import sys

work, target = Path(sys.argv[1]), sys.argv[2]
edges = {}
for line in (work / "edges").read_text().splitlines():
    if line.startswith(" "):
        edges[crate].append(line.strip())
    else:
        crate = line
        edges[crate] = []


def walk(root):
    seen = set()

    def visit(node):
        if node not in seen:
            seen.add(node)
            for child in edges[node]:
                yield from visit(child)
            yield node

    return list(visit(root))


def bodies(label):
    return "output with space/" + label.replace(":", "/").split("/")[-1] + ".bodies"


order = walk(target)
if order != (work / "order").read_text().splitlines():
    sys.exit(f"{target}: unexpected dependency order")
if target == "compiler/cli/rattle":
    expected = bytearray()
    for crate in order:
        args = ["stub", "output with space", crate, "object", "-O3", "--profile",
                "compiler/cli/rattle/profile.txt", bodies(crate)]
        args.extend(map(bodies, walk(crate)[:-1]))
        expected.extend(("\0".join(args) + "\0").encode())
    if expected != (work / "arguments").read_bytes():
        sys.exit(f"{target}: unexpected optimization arguments")
print(f"{target}: checked {len(order)} crates")
PY
done
