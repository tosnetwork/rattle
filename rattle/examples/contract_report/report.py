# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Compare the two small Rattle programs in this directory."""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
HEADER = '// Copyright 2026 TOS Network\n// SPDX-License-Identifier: Apache-2.0\n\n#![targets("x86_64-linux")]'
FUNCTION = re.compile(
    r"#\[total\]\npub fn ([a-z]+)(\([a-z0-9:, ]+\) -> u8)\n"
    r"((?:    (?:requires|ensures)(?: [a-z]+)? \{ [^{}\n]+ \}\n)+)"
    r"\{\n    ([^\n]+)\n\}"
)
BUILD = """# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

load("//bazel:rules.bzl", "rattle_binary")

rattle_binary(
    name = "review_demo",
    proved = %s,
    axioms = [],
    deps = ["//library/std"],
)
"""


def contracts(source):
    """Only these expression bodies have been reviewed for effects."""
    *blocks, main = source.removeprefix(HEADER + "\n\n").rstrip().split("\n\n")
    if not source.startswith(HEADER + "\n\n") or main != "fn main() {}" or not blocks:
        raise ValueError("unsupported program layout")
    rows = {}
    for block in blocks:
        match = FUNCTION.fullmatch(block)
        if not match:
            raise ValueError(f"unsupported function: {block}")
        name, signature, clauses, body = match.groups()
        if name in rows or body not in {"255", "x + 1", "if a < b { b } else { a }"}:
            raise ValueError(f"duplicate function or unreviewed effects: {name}")
        row = rows[name] = {
            "signature": signature,
            "requires": [],
            "ensures": [],
            "effects": "total, value parameters only, no I/O or mutation",
            "body": body,
        }
        for clause in clauses.splitlines():
            kind, text = clause.strip().split(" ", 1)
            row[kind].append(text)
    return rows


def snapshot(package, output, revision, proved):
    dest = output / revision
    dest.mkdir()
    source = (HERE / ("before.rt" if revision == "before" else "after.rt")).read_bytes()
    rows = contracts(source.decode())
    (package / "src/main.rt").write_bytes(source)
    rule = BUILD % proved
    (package / "BUILD.bazel").write_text(rule)
    (dest / "BUILD.bazel").write_text(rule)
    target = f"//{package.relative_to(ROOT)}:review_demo"
    with tempfile.TemporaryDirectory() as tmp, (dest / "build.log").open("wb") as log:
        events = Path(tmp) / "events.jsonl"
        subprocess.run(
            [
                "bazel",
                "build",
                "--define",
                "checked=off",
                "--build_event_json_file=" + str(events),
                target,
            ],
            cwd=ROOT,
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
        with events.open() as stream:
            completed = [
                event["completed"]
                for event in map(json.loads, stream)
                if event["id"].get("targetCompleted", {}).get("label") == target
            ]
        if len(completed) != 1 or not completed[0].get("success"):
            raise ValueError(f"missing successful target completion: {target}")
        if not any(
            group.get("name") == "default"
            and group.get("fileSets")
            and not group.get("incomplete")
            for group in completed[0].get("outputGroup", [])
        ):
            raise ValueError(f"missing default outputs: {target}")
        (dest / "completed.json").write_text(json.dumps(completed[0], indent=2))
    for row in rows.values():
        row["proof"] = "program verdict" if proved else "skipped"
        row["allowed_axioms"] = [] if proved else None
    return {
        "target": target,
        "source_sha256": hashlib.sha256(source).hexdigest(),
        "functions": rows,
    }


def changes(left, right):
    old, new = left["functions"], right["functions"]
    delta = {}
    for name in sorted(old.keys() | new.keys()):
        if name not in old or name not in new:
            delta[name] = "added" if name in new else "removed"
        else:
            delta[name] = {
                key: {"before": value, "after": new[name][key]}
                for key, value in old[name].items()
                if new[name][key] != value
            }
    return delta


def run(output):
    output.mkdir()
    with tempfile.TemporaryDirectory(prefix="review_", dir=HERE) as tmp:
        package = Path(tmp)
        (package / "src").mkdir()
        (package / "proofs").mkdir()
        tactic = HERE.parent / "to_rust/proofs/Lib.antt"
        (package / "proofs/Lib.antt").write_bytes(tactic.read_bytes())
        before = snapshot(package, output, "before", True)
        after = snapshot(package, output, "after", True)
        skipped = snapshot(package, output, "skipped", False)
        if after["source_sha256"] != skipped["source_sha256"]:
            raise ValueError("source changed between proved and skipped builds")
    return {
        "before": before,
        "after": after,
        "skipped": skipped,
        "revision_changes": changes(before, after),
        "verification_changes": changes(after, skipped),
    }


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python3 report.py NEW_RESULTS_DIRECTORY")
    print(json.dumps(run(Path(sys.argv[1])), indent=2, ensure_ascii=False))
