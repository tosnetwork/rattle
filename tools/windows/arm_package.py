# Copyright 2026 TOS Network
"""Build an unproved ARM64 preview from the checked command generations."""

import argparse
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
    if len(compiler) < 64 or compiler[:2] != b"MZ":
        raise ValueError("expected DOS header")
    pe = unpack_from("<I", compiler, 60)[0]
    if (
        pe < 64
        or pe + 44 > len(compiler)
        or compiler[pe : pe + 6] != b"PE\0\0\x64\xaa"
        or unpack_from("<H", compiler, pe + 24)[0] != 0x20B
        or not unpack_from("<I", compiler, pe + 40)[0]
    ):
        raise ValueError("expected ARM64 PE32+ command")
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


def build(root, revision, output):
    entries = contents(root, revision)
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
