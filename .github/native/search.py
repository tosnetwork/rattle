# Copyright 2026 TOS Network
"""Compare both documented Mathlib searches to the pinned Linux results."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path

from revision import REV

INDEX = "172b25f69c32103de87255650e2f0b1b22ef1b5c596f510eb4c7bd56f1bcfcab"
QUERIES = {
    "w": (
        ["-w", "♯", "∪", "≤"],
        "9b6e2c10b796f8c846f989cb34c7dd09fa7a2a71cc80bc29f446d961aec1093e",
    ),
    "S": (
        ["-S", "(l : List ℕ) → List.reverse l ≡ []"],
        "04977b68fac2bad355be7cc3891e7a73d451d5a2c47a5aa01afd06f20a5490a5",
    ),
}


def check_index(path):
    rows = json.loads(path.read_bytes())

    def normalize(row):
        needs, wanted, known, lemma, size, generic = row
        return [sorted(needs), sorted(wanted), sorted(known), lemma, size, generic]

    ordered = sorted(map(normalize, rows))
    digest = hashlib.sha256(
        json.dumps(ordered, separators=(",", ":")).encode()
    ).hexdigest()
    if len(rows) != 68922 or digest != INDEX:
        raise ValueError(f"Unexpected search index ({len(rows)} entries, {digest})")
    return digest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--macos", action="store_true")
    args = parser.parse_args()
    if args.macos and sys.platform != "darwin":
        parser.error("--macos requires a native macOS interpreter")
    repo = args.repo.resolve()
    dest = args.output.resolve()

    def git(*words):
        return subprocess.check_output(["git", *words], cwd=repo, text=True).strip()

    if git("rev-parse", "HEAD") != REV or git("status", "--porcelain", "--", "antt"):
        raise ValueError(f"Expected a clean antt tree at {REV}")
    dest.mkdir()
    cache = dest / "cache"
    cache.mkdir()
    env = dict(os.environ, XDG_CACHE_HOME=str(cache))
    guard = os.environ.get("ANTT_HOST_GUARD")
    result = {
        "platform": sys.platform,
        "os": platform.platform(),
        "python": sys.version,
        "commit": REV,
        "outputs": {},
    }
    for phase in ("fresh", "repeat"):
        for key, (params, expected) in QUERIES.items():
            label = f"{phase}-{key}"
            cmd = [sys.executable, "-B", "find.py", *params]
            if guard:
                cmd = ["bash", guard, *cmd]
            run = subprocess.run(
                cmd,
                cwd=repo / "antt/mathlib/tools",
                env=env,
                capture_output=True,
                check=False,
            )
            (dest / f"{label}.out").write_bytes(run.stdout)
            (dest / f"{label}.err").write_bytes(run.stderr)
            run.check_returncode()
            actual = hashlib.sha256(run.stdout).hexdigest()
            if actual != expected:
                raise ValueError(f"{label} differs from Linux ({actual})")
            result["outputs"][label] = actual
        [index] = (cache / "mathlib-antt").glob("simp-*.json")
        result[phase] = check_index(index)
        if phase == "fresh":
            stamp = (index.name, index.stat().st_mtime_ns)
        elif stamp != (index.name, index.stat().st_mtime_ns):
            raise ValueError("The second search replaced the index")
    (dest / "result.json").write_text(
        json.dumps(result, indent=2) + "\n", encoding="utf-8"
    )
    print(f"Verified both queries and the 68,922-entry index on {sys.platform}")


if __name__ == "__main__":
    main()
