# Copyright 2026 TOS Network
"""Build a deterministic x64 preview archive and test it outside the checkout."""

import argparse
import hashlib
import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from time import sleep
from zipfile import ZipFile, ZipInfo

from acceptance import BANK
from bootstrap import LIBRARIES, ROOT, graph
from pe import check_image

KIT = Path(__file__).resolve().parent / "kit"
NAME = "rattle-x64-windows"
WORK = Path("build/windows-native")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def contents(revision, work):
    if not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("expected the full Git commit")
    compiler = (work / "stage3.exe").read_bytes()
    check_image(compiler, require_manifest=True, require_unwind=True)
    if compiler != (work / "stage2.exe").read_bytes():
        raise ValueError("optimized compiler stages differ")
    entries = {
        "rattle.exe": compiler,
        "VERSION": f"experimental x86_64-windows unproved\nsource {revision}\ncompiler {digest(compiler)}\n".encode(),
        "LICENSE": Path("../LICENSE").read_bytes(),
        "NOTICE": Path("../NOTICE").read_bytes(),
        "notices/rattle/NOTICE": Path("NOTICE").read_bytes(),
        "README.md": (KIT / "README.md").read_bytes(),
        "build.ps1": (KIT / "build.ps1").read_bytes(),
        "example/src/main.rt": (work / "bank/src/main.rt").read_bytes(),
        "example/expected.txt": (BANK / "expected.txt").read_bytes(),
    }
    rows = []
    for key, path, deps in graph(work):
        if key not in LIBRARIES.split(","):
            continue
        rows.append(f"{key}={','.join([path.as_posix(), *deps])}\n")
        for file in path.parent.rglob("*"):
            if file.is_file():
                entries[file.as_posix()] = file.read_bytes()
    if [row.partition("=")[0] for row in rows] != LIBRARIES.split(","):
        raise ValueError("library order changed")
    entries["libraries.txt"] = "".join(rows).encode()
    for directory in ("library/third_party", "third_party", "compiler"):
        for file in Path(directory).rglob("*"):
            if file.is_file() and file.name.upper().startswith(
                ("COPYRIGHT", "COPYING", "LICENSE", "UNLICENSE", "NOTICE")
            ):
                entries["notices/rattle/" + file.as_posix()] = file.read_bytes()
    if len({key.casefold() for key in entries}) != len(entries):
        raise ValueError("case-insensitive name collision")
    entries["SHA256SUMS"] = "".join(
        f"{digest(data)}  {name}\n" for name, data in sorted(entries.items())
    ).encode()
    return entries


def archive(output, entries, *, root=NAME):
    with ZipFile(output, "x") as package:
        for name, data in sorted(entries.items()):
            info = ZipInfo(f"{root}/{name}")
            info.create_system = 3
            info.external_attr = (0o100755 if name == "rattle.exe" else 0o100644) << 16
            package.writestr(info, data)


def relocate(kit, target):
    """Allow Windows a bounded interval to release the just-used kit."""
    for delay in (0.1, 0.2, 0.4, 0.8, 1.6):
        try:
            return kit.rename(target)
        except PermissionError as error:
            if getattr(error, "winerror", None) not in (5, 32):
                raise
            print(
                f"Kit rename hit WinError {error.winerror}, retrying in {delay}s",
                flush=True,
            )
            sleep(delay)
    return kit.rename(target)


def exercise(entries):
    with TemporaryDirectory(prefix="Rattle test ") as temp:
        folder = Path(temp)
        first = folder / "one.zip"
        second = folder / "two.zip"
        archive(first, entries)
        archive(second, entries)
        if first.read_bytes() != second.read_bytes():
            raise ValueError("archives differ")
        kit = folder / NAME
        client = folder / "用户 workspace"
        client.mkdir()
        system = Path(os.environ["SystemRoot"]) / "System32"
        shell = system / "WindowsPowerShell/v1.0/powershell.exe"
        subprocess.run(
            [
                shell,
                "-NoProfile",
                "-NonInteractive",
                "-File",
                KIT.parent / "install-preview.ps1",
                "-Archive",
                first,
                "-Sha256",
                digest(second.read_bytes()),
                "-Destination",
                kit,
            ],
            cwd=client,
            check=True,
            env=dict(os.environ, PATH=str(system)),
            timeout=300,
        )
        for name, data in entries.items():
            if (kit / name).read_bytes() != data:
                raise ValueError(f"changed after installation: {name}")
        for prefix in ("initial", "moved"):
            if prefix == "moved":
                kit = relocate(kit, folder / "另一份 Rattle kit")
            for name, mode in (
                ("dev", []),
                ("baseline", ["-Baseline"]),
                ("O3", ["-Optimize"]),
            ):
                output = client / f"{prefix}-{name}.exe"
                subprocess.run(
                    [
                        shell,
                        "-NoProfile",
                        "-NonInteractive",
                        "-File",
                        kit / "build.ps1",
                        kit / "example/src/main.rt",
                        output,
                        *mode,
                    ],
                    cwd=client,
                    check=True,
                    env=dict(os.environ, PATH=str(system)),
                    timeout=300,
                )
                image = output.read_bytes()
                check_image(image, require_manifest=True, require_unwind=True)
                if (
                    prefix == "moved"
                    and image != (client / f"initial-{name}.exe").read_bytes()
                ):
                    raise ValueError(
                        f"relocating the kit changed the {name} executable"
                    )
                result = subprocess.check_output([output], cwd=client, timeout=30)
                if result != entries["example/expected.txt"]:
                    raise ValueError(f"unexpected example output {result!r}")
        invalid = client / "wrong.rt"
        invalid.write_bytes(
            b'#![targets("x86_64-windows")]\nfn main() { let x: i32 = "bad"; }\n'
        )
        failed = client / "wrong.exe"
        result = subprocess.run(
            [
                shell,
                "-NoProfile",
                "-NonInteractive",
                "-File",
                kit / "build.ps1",
                invalid,
                failed,
            ],
            cwd=client,
            env=dict(os.environ, PATH=str(system)),
            check=False,
            capture_output=True,
            timeout=300,
        )
        if (
            result.returncode != 1
            or b"expected `i32`" not in result.stderr
            or failed.exists()
        ):
            raise ValueError(f"unexpected error response {result!r}")
        print("Relocated dev, baseline, optimized and negative builds passed")
        return first.read_bytes()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("revision")
    args = parser.parse_args()
    os.chdir(ROOT)
    entries = contents(args.revision, WORK)
    tested = exercise(entries)
    output = WORK / (NAME + ".zip")
    with output.open("xb") as out:
        out.write(tested)
    checksum = digest(tested)
    output.with_suffix(".zip.sha256").write_text(
        f"{checksum}  {output.name}\n", encoding="ascii", newline="\n"
    )
    print(checksum, output)
