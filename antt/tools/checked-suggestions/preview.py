# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Preview two edits for one fixed AnTT goal and check the selected term."""

import argparse
import difflib
import json
import subprocess
import tempfile
from pathlib import Path

SOURCE = """-- Copyright 2026 TOS Network
pub apply_fn : (A B : Type 0) → (A → B) → A → B
apply_fn A B f x = ?result
"""
CANDIDATES = ("x", "f x")


def run(*command):
    try:
        return subprocess.run(
            command, check=True, timeout=30, stdout=subprocess.PIPE
        ).stdout
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            f"unverified: {error}\n{error.stdout.decode(errors='replace')}"
        ) from error
    except (OSError, subprocess.SubprocessError) as error:
        raise SystemExit(f"unverified: {error}") from error


def locate(path):
    info = json.loads(run("antt", "info", "--json", f"{path}:3:20"))
    if (
        info["version"] != 3
        or info["file"] != str(path)
        or info["caught"]
        or info["refused"] is not None
        or len(info["diagnostics"]) != 1
    ):
        raise SystemExit("unexpected analysis of the example")
    goal = info["diagnostics"][0]
    token = info["token"]
    start, end = token["span"]
    data = SOURCE.encode()
    if (
        goal["kind"] != "Goal"
        or goal["message"] != "⊢ B"
        or goal["start"] != {"line": 3, "column": 20}
        or goal["end"] != {"line": 3, "column": 27}
        or token["kind"] != "hole"
        or data[start:end] != b"?result"
    ):
        raise SystemExit("diagnostic and source disagree")
    print("src/Lib.antt:3:20-27", goal["message"])
    print(info["hover"]["context"])
    return data[:start].decode(), data[end:].decode()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", choices=CANDIDATES)
    choice = parser.parse_args().check
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        (root / "antt-project.json").write_text('{"name":"demo"}', encoding="utf-8")
        path = root / "src/Lib.antt"
        path.parent.mkdir()
        path.write_text(SOURCE, encoding="utf-8")
        before, after = locate(path)
        for term in CANDIDATES:
            diff = difflib.unified_diff(
                SOURCE.splitlines(True),
                (before + term + after).splitlines(True),
                fromfile="src/Lib.antt",
                tofile=f"candidate: {term}",
            )
            print("".join(diff), end="")
        if choice is None:
            return
        path.write_text(before + choice + after, encoding="utf-8")
        # These two terms use the same application syntax in both languages.
        lean = root / "Check.lean"
        lean.write_text(
            f"example (A B : Type) (f : A → B) (x : A) : B := {choice}\n",
            encoding="utf-8",
        )
        run("antt", "check", "--no-cache", str(path.parent))
        run("lean", "-DwarningAsError=true", str(lean))
    print(f"solved in the temporary project: {choice}")


if __name__ == "__main__":
    main()
