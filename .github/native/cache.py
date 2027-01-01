# Copyright 2026 TOS Network
"""Replay the AnTT cache transitions on one native host with relinks and an optional checker edit."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from checker_source import MARKER


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def snapshot(cache):
    return {
        str(p.relative_to(cache)): hashlib.sha256(p.read_bytes()).hexdigest()
        for p in cache.rglob("*")
        if p.is_file()
    }


def link_uuid(headers):
    """Read otool -l output for one thin executable."""
    ids = re.findall(r"^\s*uuid\s+(\S+)", headers, re.MULTILINE)
    count = len(re.findall(r"^\s*cmd\s+LC_UUID\s*$", headers, re.MULTILINE))
    require("LC_MAIN" in headers, "expected a Mach-O executable")
    require(count == len(ids) <= 1, "expected at most one LC_UUID")
    if not ids:
        return None
    value = ids[0].replace("-", "").lower()
    require(re.fullmatch("[a-f0-9]{32}", value), "invalid LC_UUID")
    return None if value == "0" * 32 else value


def zero_uuid(image, uuid):
    """Keep LC_UUID present so dyld can start the ad hoc signed test copy."""
    require(uuid and len(uuid) == 32, "expected a nonzero Mach-O identity")
    command = bytes.fromhex("1b00000018000000")
    original = command + bytes.fromhex(uuid)
    require(image.count(original) == 1, "expected one matching LC_UUID")
    return image.replace(original, command + bytes(16))


def fallback(source, target):
    headers = subprocess.check_output(["otool", "-l", source], text=True)
    image = zero_uuid(source.read_bytes(), link_uuid(headers))
    with target.open("xb") as stream:
        stream.write(image)
    target.chmod(0o755)
    subprocess.run(["codesign", "--force", "--sign", "-", target], check=True)
    subprocess.run(["codesign", "--verify", target], check=True)


def variant(tag):
    if tag.startswith("checker"):
        return "checker"
    if tag.startswith("changed"):
        return "updated"
    if tag.startswith("missing"):
        return "noid"
    return "regular"


def check_stamps(stamps):
    require(stamps["cold"] == stamps["warm"] == stamps["restored"], "regular stamp")
    require(
        stamps["changed"] == stamps["changed-warm"] != stamps["cold"], "changed stamp"
    )
    require(stamps["missing1"] != stamps["missing2"], "fallback reused process stamp")
    sources = {
        stamp.split(".")[0]
        for tag, stamp in stamps.items()
        if variant(tag) != "checker"
    }
    require(len(sources) == 1, "source stamp changed on relink")
    if "checker" in stamps:
        require(stamps["checker"] == stamps["checker-warm"], "unstable checker")
        require(
            stamps["checker"].split(".")[0] not in sources,
            "checker source stamp unchanged",
        )
        require(
            stamps["checker"].split(".bid-")[-1]
            not in {stamps[k].split(".bid-")[-1] for k in ("cold", "changed")},
            "checker linker identity unchanged",
        )
        require(
            stamps["cold"] == stamps["rollback"] == stamps["rollback-warm"],
            "rollback stamp",
        )


def check_files(folder, stamps):
    records = {}
    for tag in stamps:
        files = json.loads((folder / (tag + ".files.json")).read_text())
        top = files.get("records/incr.Top.decls.oantt", "")
        require(re.fullmatch("[0-9a-f]{64}", top), tag + " missing Top records")
        key = variant(tag)
        if key == "noid":
            require(files == records["regular"], tag + " changed cache")
        else:
            require(
                files == records.setdefault(key, files),
                tag + " inconsistent cache contents",
            )
    require(
        len({f["records/incr.Top.decls.oantt"] for f in records.values()})
        == len(records),
        "distinct builds shared Top records",
    )


def check_ids(stamps, ids):
    for tag in stamps:
        key = variant(tag)
        if key == "noid":
            continue
        require(ids[key] and stamps[tag].endswith(".bid-" + ids[key]), tag + " UUID")
    require(ids["noid"] is None, "fallback executable has a UUID")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ("repo", "regular", "noid", "updated", "output"):
        parser.add_argument(key, type=Path)
    parser.add_argument("--macos", action="store_true")
    parser.add_argument(
        "--checker", type=Path, help="executable built with checker_source.py"
    )
    args = parser.parse_args()
    if args.macos:
        require(platform.system() == "Darwin", "requires native macOS")
    dest = args.output.resolve()
    dest.mkdir()
    ids = {}
    if args.macos:
        for key in ["regular", "noid", "updated"] + (
            ["checker"] if args.checker else []
        ):
            binary = getattr(args, key).resolve()
            headers = subprocess.check_output(["otool", "-l", str(binary)], text=True)
            (dest / (key + ".headers")).write_text(headers)
            ids[key] = link_uuid(headers)
    cache = dest / "cache"
    cache.mkdir()
    project = dest / "incr"
    shutil.copytree(args.repo / "antt/fixtures/surface/libraries/incr", project)
    exe = dest / "antt"
    stamps = {}
    results = []
    steps = [
        ("cold", args.regular, False),
        ("warm", args.regular, True),
        ("missing1", args.noid, False),
        ("missing2", args.noid, False),
        ("restored", args.regular, True),
        ("changed", args.updated, False),
        ("changed-warm", args.updated, True),
    ]
    if args.checker:
        steps.extend(
            [
                ("checker", args.checker, False),
                ("checker-warm", args.checker, True),
                ("rollback", args.regular, False),
                ("rollback-warm", args.regular, True),
            ]
        )
    for tag, source, expected in steps:
        staged = dest / "next"
        shutil.copy2(source, staged)
        staged.replace(exe)
        prior = snapshot(cache)
        env = dict(os.environ, ANTT_CACHE_DIR=str(cache))
        cmd = [str(exe), "report", "src/Top.antt"]
        guard = os.environ.get("ANTT_HOST_GUARD")
        if guard:
            cmd = ["bash", str(Path(guard).resolve()), *cmd]
        proc = subprocess.run(
            cmd, check=False, cwd=project, env=env, capture_output=True, timeout=120
        )
        (dest / (tag + ".json")).write_bytes(proc.stdout)
        (dest / (tag + ".err")).write_bytes(proc.stderr)
        proc.check_returncode()
        require(
            (MARKER.encode() in proc.stderr.splitlines())
            == (variant(tag) == "checker"),
            tag + " checker marker",
        )
        doc = json.loads(proc.stdout)
        stamp = stamps[tag] = doc["antt"]["kernel_build"]
        (decl,) = doc["declarations"]
        trust = doc["trust"]
        require(
            not doc["caught"]
            and not trust["assumed"]
            and not trust["native_extensions"],
            tag + " trust",
        )
        require(trust["clean"] is (not expected), tag + " trust status")
        require(
            trust["on_trust"] == (["incr.Top.p"] if expected else []),
            tag + " trust list",
        )
        require(
            ("incr.Top" in trust.get("elaboration_from_cache", [])) == expected,
            tag + " cache provenance",
        )
        require(
            decl["name"] == "p" and decl["status"] == "admitted" and not decl["errors"],
            tag + " declaration",
        )
        require(decl["reused"] is expected, tag + " reuse")
        require(decl["kernel_checked"] is (not expected), tag + " kernel")
        after = snapshot(cache)
        (dest / (tag + ".files.json")).write_text(
            json.dumps(after, sort_keys=True, indent=2) + "\n"
        )
        if tag.startswith("missing"):
            require(".unidentified-" in stamp, tag + " fallback")
            require(
                b"cannot tell which build it is" in proc.stderr
                and b"runs without the cache" in proc.stderr,
                tag + " missing warning",
            )
            require(prior and after == prior, tag + " wrote to cache")
        else:
            require(".bid-" in stamp, tag + " linker")
            require(
                b"runs without the cache" not in proc.stderr,
                tag + " unexpected warning",
            )
        results.append((tag, stamp, decl["reused"], decl["kernel_checked"]))
        print(*results[-1], flush=True)
    check_stamps(stamps)
    check_files(dest, stamps)
    if args.macos:
        check_ids(stamps, ids)
    (dest / "results.json").write_text(
        json.dumps({"platform": platform.platform(), "runs": results}, indent=2) + "\n"
    )


if __name__ == "__main__":
    main()
