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

FIXTURES = Path(__file__).resolve().parents[2] / "antt/fixtures/surface"


def report(exe, cache, path, *, reject=False, warm=False):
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
    trust = doc["trust"]
    require(
        not doc["caught"] and not trust["assumed"] and not trust["native_extensions"],
        trust,
    )
    require(trust["clean"] is not warm, trust)
    require(("incr.Top" in trust.get("elaboration_from_cache", [])) == warm, trust)
    rows = doc["declarations"]
    require(rows, path)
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
    return doc["antt"]["kernel_build"]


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
        cold = report(exe, cache, top)
        require(report(exe, cache, top, warm=True) == cold, "unstable kernel identity")
        if os.name == "nt":
            digest = hashlib.sha256(exe.read_bytes()).hexdigest()
            require(cold.endswith(".bid-" + digest), cold)
        print(cold)


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
