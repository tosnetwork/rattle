# Copyright 2026 TOS Network
"""Check a fresh, isolated Git checkout and record native AnTT fixture results."""

import argparse
import hashlib
import json
import os
import platform
import subprocess
import tempfile
from pathlib import Path

from verify_checkout import input_hash


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def audit(repo, commit, links):
    require(git(repo, "rev-parse", "HEAD").decode().strip() == commit, "commit")
    require(git(repo, "write-tree") == git(repo, "rev-parse", "HEAD^{tree}"), "tree")
    require(not git(repo, "status", "--porcelain"), "dirty checkout")
    count = sources = symlinks = 0
    digest = hashlib.sha256()
    for record in git(repo, "ls-files", "-sz").split(b"\0"):
        if not record:
            continue
        mode, raw = record.split(b"\t", 1)
        name = raw.decode()
        path = repo / name
        count += 1
        if mode.startswith(b"120000 "):
            symlinks += 1
            require(path.is_symlink() == links, f"wrong link type {name}")
            if links and (name.endswith(".antt") or path.name == "antt-project.json"):
                require(path.exists(), f"broken link {name}")
            continue
        if name.endswith(".antt") or path.name == "antt-project.json":
            data = path.read_bytes()
            require(b"\r" not in data, f"CR in {name}")
            digest.update(raw + b"\0" + hashlib.sha256(data).digest())
            sources += 1
    require(sources > 0 and symlinks > 0, "empty checkout")
    return {
        "paths": count,
        "sources": sources,
        "links": symlinks,
        "source_sha256": digest.hexdigest(),
    }


def fixture_inputs(folder):
    return {
        p.relative_to(folder).as_posix(): p.read_bytes().decode("utf-8")
        for p in sorted(folder.rglob("*"))
        if p.suffix == ".antt" or p.name == "antt-project.json"
    }


def replay_fixture(reference, fixture, out):
    inputs = reference["inputs"]
    expected = fixture_inputs(fixture)
    require(inputs == expected and expected, "fixture input mismatch")
    replay = out / "replay"
    replay.mkdir()
    for name in expected:
        path = replay / name
        path.parent.mkdir(exist_ok=True, parents=True)
        path.write_bytes(inputs[name].encode("utf-8"))
    return replay


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    parser.add_argument("--antt", type=Path)
    parser.add_argument("--compare", type=Path)
    parser.add_argument("--links", action="store_true")
    parser.add_argument("--lf", action="store_true")
    parser.add_argument("--export-inputs", action="store_true")
    parser.add_argument("--replay", type=Path)
    args = parser.parse_args()
    if args.replay and (not args.antt or platform.system() != "Linux"):
        parser.error("--replay requires Linux and --antt")
    out = args.output.resolve()
    out.mkdir()
    commit = (
        git(args.repo, "rev-parse", "--verify", args.revision + "^{commit}")
        .decode()
        .strip()
    )
    with tempfile.TemporaryDirectory(dir=out, prefix="git-") as tmp:
        repo = Path(tmp) / "r"
        git(
            out,
            "clone",
            "--quiet",
            "--no-checkout",
            "--no-local",
            str(args.repo.resolve()),
            str(repo),
        )
        for key, value in [
            ("autocrlf", not args.lf),
            ("symlinks", args.links),
            ("protectNTFS", True),
        ]:
            git(repo, "config", "core." + key, str(value).lower())
        git(repo, "checkout", "--quiet", "--detach", commit)
        ordinary = (repo / "antt/crates/antt/build.rs").read_bytes()
        require((b"\r\n" in ordinary) == (not args.lf), "autocrlf control")
        report = dict(
            host=platform.platform(),
            wine_environment=any(
                key in os.environ
                for key in ("WINECONFIGDIR", "WINEPREFIX", "WINELOADER")
            ),
            git=git(repo, "--version").decode().strip(),
            commit=commit,
            autocrlf=not args.lf,
            symlinks=args.links,
            **audit(repo, commit, args.links),
        )
        report["fixtures"] = {}
        fixture = repo / "antt/fixtures/surface/libraries/incr"
        if args.export_inputs:
            report["inputs"] = fixture_inputs(fixture)
        if args.replay:
            origin = json.loads(args.replay.read_text(encoding="utf-8"))
            for key in ("commit", "paths", "sources", "links", "source_sha256"):
                require(origin[key] == report[key], "replay mismatch " + key)
            require(origin["autocrlf"] is True, "expected automatic CRLF checkout")
            fixture = replay_fixture(origin, fixture, out)
            report["replayed_from"] = origin["host"]
            report["input_count"] = len(origin["inputs"])
            report["input_sha256"] = input_hash(origin["inputs"])
        if args.antt:
            for name in ("Base", "Defs", "Mid", "Top"):
                cmd = [str(args.antt.resolve()), "report", f"src/{name}.antt"]
                if os.environ.get("ANTT_HOST_GUARD"):
                    cmd = [
                        "bash",
                        str(Path(os.environ["ANTT_HOST_GUARD"]).resolve()),
                        *cmd,
                    ]
                run = subprocess.run(
                    cmd,
                    check=False,
                    cwd=fixture,
                    capture_output=True,
                    timeout=120,
                    env=dict(os.environ, ANTT_CACHE_DIR=str(out / ("cache-" + name))),
                )
                (out / (name + ".json")).write_bytes(run.stdout)
                (out / (name + ".err")).write_bytes(run.stderr)
                run.check_returncode()
                doc = json.loads(run.stdout)
                require(doc["trust"]["clean"] and not doc["caught"], name)
                rows = [
                    [x["name"], x["status"], x["errors"], x["depends_on"]]
                    for x in doc["declarations"]
                ]
                require(
                    rows and all(row[1] == "admitted" and not row[2] for row in rows),
                    name,
                )
                report["fixtures"][name] = rows
            require(
                not git(repo, "status", "--porcelain"), "fixtures modified checkout"
            )
        if args.compare:
            reference = json.loads(args.compare.read_text(encoding="utf-8"))
            for key in ("commit", "paths", "sources", "links", "source_sha256"):
                require(reference[key] == report[key], "mismatch " + key)
            if args.antt:
                require(reference["fixtures"] == report["fixtures"], "fixture mismatch")
        print(json.dumps({k: v for k, v in report.items() if k != "inputs"}))
        (out / "result.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    main()
