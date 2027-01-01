# Copyright 2026 TOS Network
"""Compute the same trusted logic inputs as bootstrap/steps.sh on Windows."""

import hashlib
import re
from pathlib import Path


def call_table(root):
    modules = []
    for row in (
        Path("logic/linux/table/model.lock").read_text(encoding="utf-8").splitlines()
    ):
        expected, name = row.split()
        module = Path(*Path(name).parts[3:])
        body = (Path("../x86-model") / name).read_bytes()
        if body.startswith(b"-- Copyright "):
            header = re.match(
                rb"(?:--[^\r\n]*\n)*?-- (?:SPDX-License-Identifier: |Modified by )[^\r\n]*\n",
                body,
            )
            if header:
                body = body[header.end() :]
        if hashlib.sha256(body).hexdigest() != expected:
            raise ValueError(f"model.lock mismatch for {name}")
        dest = root / module
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(
            re.sub(rb"\bX86(?:User)?\.([A-Z])", rb"RattleCallTable.\1", body)
        )
        modules.append(module)
    for module in modules:
        parent = root
        for part in module.with_suffix("").parts:
            if not parent.with_suffix(".antt").exists():
                index = parent / "Lib.antt"
                line = f"pub mod {part}\n".encode()
                previous = index.read_bytes() if index.exists() else b""
                if line not in previous.splitlines(keepends=True):
                    index.write_bytes(previous + line)
            parent = parent / part


def logic(work):
    table = work / "call-table/src"
    call_table(table)
    folders = {
        "antt:std": "antt/lib",
        "antt:text": "antt/lib/native-text",
        "antt:native": "antt/lib/native",
        "antt:reals": "antt/lib/reals",
    }
    libs = {}
    rows = []
    source = Path("bazel/BUILD.bazel").read_text(encoding="utf-8")
    for group in ("compiler_logic", "stated_logic", "logic"):
        block = source.split(f'name = "{group}",')[1].split("\n)")[0]
        for label, name in re.findall(r'"//([^"]+)": "([^"]+)",', block):
            root = (
                table
                if label == "logic/linux/table"
                else Path(folders.get(label, label.replace("antt:", "antt/port/")))
                / "src"
            )
            files = sorted(p.relative_to(root).as_posix() for p in root.rglob("*.antt"))
            if not files or name in libs:
                raise ValueError(f"invalid logic library {name}")
            libs[name] = root
            data = b"".join((root / f).read_bytes() + b"\0" for f in files)
            digest = hashlib.sha256(len(data).to_bytes(8, "little") + data).hexdigest()
            rows.append(" ".join([name, digest, *files]) + "\n")
        if group == "stated_logic":
            hashes = "".join(rows).encode()
    (work / "logic.hashes").write_bytes("".join(rows).encode())
    module = work / "logic-hashes/src/lib.rt"
    module.parent.mkdir(parents=True)
    module.write_bytes(
        b'#![dialect(Rust)]\npub const HASHES: &str = "' + hashes + b'";\n'
    )
    return libs
