# Copyright 2026 TOS Network
"""Run the same AnTT proof twins and incremental project on Linux and Windows."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

from cache import require
from checker_source import MARKER

FIXTURES = Path(__file__).resolve().parents[2] / "antt/fixtures/surface"


def report(exe, cache, path, *, reject=False, warm=False, marker=False, missing=False):
    proc = subprocess.run(
        [exe, "report", path.name],
        cwd=path.parent,
        check=False,
        capture_output=True,
        timeout=120,
        env=dict(os.environ, ANTT_CACHE_DIR=str(cache / path.stem)),
    )
    require(
        proc.returncode == int(reject), (path, proc.returncode, proc.stderr[-1024:])
    )
    doc = json.loads(proc.stdout)
    stamp = doc["antt"]["kernel_build"]
    if marker:
        require(MARKER.encode() in proc.stderr.splitlines(), proc.stderr[-1024:])
    if missing:
        require(
            ".unidentified-" in stamp and b"runs without the cache" in proc.stderr,
            stamp,
        )
    else:
        require(".bid-" in stamp, stamp)
    trust = doc["trust"]
    require(
        not doc["caught"] and not trust["assumed"] and not trust["native_extensions"],
        trust,
    )
    require(trust["clean"] is not warm, trust)
    require(("incr.Top" in trust.get("elaboration_from_cache", [])) == warm, trust)
    rows = doc["declarations"]
    require(rows, path)
    if path.name.startswith("AnOpaqueDefinition"):
        (proof,) = [row for row in rows if row["name"] == "double-one"]
        require(proof["kernel_checked"] and not proof["reused"], proof)
    if path.name == "Top.antt":
        (decl,) = rows
        require(
            decl["name"] == "p"
            and decl["reused"] is warm
            and decl["kernel_checked"] is not warm,
            decl,
        )
    failures = [
        (r["name"], r["status"], [e["kind"] for e in r["errors"]])
        for r in rows
        if r["status"] != "admitted" or r["errors"]
    ]
    require(
        failures == ([("double-one", "rejected", ["TypeMismatch"])] if reject else []),
        failures,
    )
    print(path.name, "warm" if warm else "cold", failures or "accepted")
    return stamp


def main(exe):
    with TemporaryDirectory() as tmp:
        cache = Path(tmp)
        report(
            exe,
            cache,
            FIXTURES / "accept/opaque/AnOpaqueDefinitionAndALemmaThatUnfoldsIt.antt",
        )
        report(
            exe,
            cache,
            FIXTURES / "reject/opaque/ReflAtAnOpaqueDefinitionWithoutTheClause.antt",
            reject=True,
        )
        top = FIXTURES / "libraries/incr/src/Top.antt"
        limited = subprocess.run(
            [exe, "report", "--process-memory", "1MiB", top.name],
            cwd=top.parent,
            capture_output=True,
            check=False,
            timeout=120,
            env=dict(os.environ, ANTT_CACHE_DIR=str(cache / "limited")),
        )
        require(
            limited.returncode == 3
            and not limited.stdout
            and b"out of room" in limited.stderr,
            limited,
        )
        print("1 MiB process limit stopped the checker without a verdict")
        cold = report(exe, cache, top)
        require(report(exe, cache, top, warm=True) == cold, "unstable kernel identity")
        if os.name == "nt":
            digest = hashlib.sha256(exe.read_bytes()).hexdigest()
            require(cold.endswith(".bid-" + digest), cold)
        print(cold)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
