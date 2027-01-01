# Copyright 2026 TOS Network
"""Build an unproved ARM64 preview from the checked command generations."""

import argparse
import hashlib
import re
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory

from package import archive, digest

NAME = "rattle-arm64-windows"
CRATES = """core=core/lib.rt
os=os/lib.rt,core
access=access/lib.rt,core,os
global=global/lib.rt,core
alloc=alloc/lib.rt,core,global
heap=heap/lib.rt,core,access,os
std=std/lib.rt,core,access,alloc,global,heap,os
"""


def arm_header(data):
    if len(data) < 64 or data[:2] != b"MZ":
        raise ValueError("expected DOS header")
    pe = unpack_from("<I", data, 60)[0]
    if (
        pe < 64
        or pe + 264 > len(data)
        or data[pe : pe + 6] != b"PE\0\0\x64\xaa"
        or unpack_from("<H", data, pe + 20)[0] != 240
        or unpack_from("<H", data, pe + 24)[0] != 0x20B
        or not unpack_from("<I", data, pe + 40)[0]
    ):
        raise ValueError("expected ARM64 PE32+ executable")
    return pe


def contents(root, revision):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("expected the full source commit")
    rattle = root / "rattle"
    build = rattle / "windows-arm64/build"
    command = build / "command-probe"
    kit = command / "Rattle ARM64"
    compiler = (kit / "rattle.exe").read_bytes()
    for name in ("first.exe", "command-2.exe", "command-3.exe"):
        if (command / name).read_bytes() != compiler:
            raise ValueError(f"command generation differs: {name}")
    arm_header(compiler)
    entries = {
        "rattle.exe": compiler,
        "VERSION": f"experimental aarch64-windows unproved\nsource {revision}\ncompiler {digest(compiler)}\n".encode(),
        "LICENSE": (root / "LICENSE").read_bytes(),
        "NOTICE": (root / "NOTICE").read_bytes(),
        "example/main.rt": (build / "library-probe/use_std.rt").read_bytes(),
        "README.md": Path(__file__).with_name("ARM64-KIT.md").read_bytes(),
        "library/crates.txt": (kit / "library/crates.txt").read_bytes(),
    }
    if entries["library/crates.txt"] != CRATES.encode():
        raise ValueError("unexpected ARM64 library graph")
    for row in CRATES.splitlines():
        name = row.split("=")[0]
        folder = kit / "library" / name
        for path in folder.rglob("*"):
            if path.is_file() and path.suffix in (".rt", ".rs"):
                entries[path.relative_to(kit).as_posix()] = path.read_bytes()
        if not entries.get(f"library/{name}/lib.rt"):
            raise ValueError(f"missing library {name}")
    for notice in ("LICENSE", "NOTICE"):
        entries[f"notices/rattle/{notice}"] = (rattle / notice).read_bytes()
    for directory in ("library", "third_party", "compiler"):
        for path in (rattle / directory).rglob("*"):
            if (
                path.name.upper().startswith(
                    ("COPYRIGHT", "COPYING", "LICENSE", "UNLICENSE", "NOTICE")
                )
                and path.is_file()
            ):
                entries["notices/rattle/" + path.relative_to(rattle).as_posix()] = (
                    path.read_bytes()
                )
    if len({name.casefold() for name in entries}) != len(entries):
        raise ValueError("case-insensitive name collision")
    entries["SHA256SUMS"] = "".join(
        f"{digest(data)}  {name}\n" for name, data in sorted(entries.items())
    ).encode()
    return entries


def source_identifiers(rattle):
    """Reproduce Get-HashSource on the tree after ARM64 driver preparation."""
    records = []
    for folder in (rattle / "compiler", rattle / "windows-arm64/native"):
        if not folder.is_dir():
            raise ValueError(f"missing source tree: {folder}")
        for path in folder.rglob("*"):
            name = "/" + path.relative_to(folder).as_posix()
            if (
                path.suffix.lower() not in (".rt", ".ps1")
                or "/tests/" in name.lower()
                or not path.is_file()
            ):
                continue
            data = path.read_text(encoding="utf-8-sig").encode()
            records.append(f"{name} {hashlib.sha256(data).hexdigest().upper()}")
    # .NET ordinal order compares UTF-16 code units.
    records.sort(key=lambda record: record.encode("utf-16-be"))
    body = "\n".join(records)
    return {
        name: hashlib.sha256(f"{name}\n{body}".encode()).hexdigest()[:16].encode()
        for name in ("rattle", "rattle-prove")
    }


def check_identity(data, token, name):
    """Check the linked literal in the ARM64 emitter's read-only section."""
    error = f"unexpected ARM64 image or source identifier: {name}"
    pe = arm_header(data)
    end = pe + 264 + 40 * unpack_from("<H", data, pe + 6)[0]
    if end > len(data) or data.count(token) != 1:
        raise ValueError(error)
    found = False
    for pos in range(pe + 264, end, 40):
        label, size, _, raw, start = unpack_from("<8sIIII", data, pos)
        if label != b".rdata\0\0":
            continue
        if (
            found
            or unpack_from("<I", data, pos + 36)[0] != 0x40000040
            or start < end
            or start + raw > len(data)
            or data.find(token, start, start + min(size, raw)) < 0
        ):
            raise ValueError(error)
        found = True
    if not found:
        raise ValueError(error)


def check_build(rattle, compiler):
    ids = source_identifiers(rattle)
    build = rattle / "windows-arm64/build"
    for program, folder in (
        ("rattle", "command-probe"),
        ("rattle-prove", "proof-host"),
    ):
        token = ids[program]
        root = build / folder
        module = (root / "source/hash/lib.rt").read_bytes()
        if re.findall(
            rb'^pub const HASH: &\[u8\] = b"([0-9a-f]{16})";\r?$', module, re.MULTILINE
        ) != [token]:
            raise ValueError(f"unexpected source module: {program}")
        if program == "rattle":
            check_identity(compiler, token, "rattle.exe")
            for mode in ("baseline", "O3"):
                for suffix in ("", "-repeat"):
                    name = f"{mode}{suffix}.exe"
                    check_identity((root / name).read_bytes(), token, name)
        else:
            check_identity((root / "rattle-prove.exe").read_bytes(), token, program)


def build(root, revision, output):
    entries = contents(root, revision)
    check_build(root / "rattle", entries["rattle.exe"])
    with TemporaryDirectory(dir=output.parent) as folder:
        first = Path(folder) / "first.zip"
        archive(first, entries, root=NAME)
        archive(output, entries, root=NAME)
        if output.read_bytes() != first.read_bytes():
            raise ValueError("ARM64 archives differ")
    print(digest(output.read_bytes()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("revision")
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build(args.root, args.revision, args.output)
