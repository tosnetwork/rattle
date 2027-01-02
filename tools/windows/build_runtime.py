# Copyright 2026 TOS Network
"""Build the experimental x64 runtime from a disposable prototype export."""

import hashlib
import os
import re
import struct
import subprocess
import tempfile
from pathlib import Path

DIGESTS = {
    "prestart": "3e144b2a44b8b613a7f4b187a7e872d4aade68ccbfcb1963e79315598d5bb1d5",
    "system_call": "6d4b293df4209552156aadc5c41419c54e56c9a3f6bbffb982f468ac95926fdc",
}


def offsets(source, work):
    entries = re.findall(
        r'^    \(([0-9]+), "([A-Za-z0-9_]+)"\),$', source, re.MULTILINE
    )
    if not entries:
        raise ValueError("missing Windows import list")
    # One terminating null pointer per preceding DLL.
    slots = {name: i + int(dll) for i, (dll, name) in enumerate(entries)}
    if len(slots) != len(entries):
        raise ValueError("duplicate Windows import")
    (work / "offsets.inc").write_bytes(
        "".join(f".set IAT_{n}, {8 * i}\n" for n, i in slots.items()).encode()
    )
    (work / "iat.h").write_bytes(
        "".join(f"#define SLOT_{n} {i}\n" for n, i in slots.items()).encode()
    )


def text_section(data, *, linked):
    coff = 0
    if linked:
        signature = struct.unpack_from("<I", data, 60)[0]
        if data[:2] != b"MZ" or data[signature : signature + 4] != b"PE\0\0":
            raise ValueError("expected a linked PE")
        coff = signature + 4
    machine, count, optional = struct.unpack_from("<HH12xH", data, coff)
    if machine != 0x8664 or not count or optional != (240 if linked else 0):
        raise ValueError("unexpected x64 COFF header")
    section = coff + 20 + optional
    name, virtual, address, raw, offset = struct.unpack_from("<8s4I", data, section)
    if name != b".text\0\0\0" or not raw or offset + raw > len(data):
        raise ValueError("missing or truncated .text")
    if linked:
        magic, entry = struct.unpack_from("<H14xI", data, coff + 20)
        flags = struct.unpack_from("<I", data, section + 36)[0]
        if (
            count != 1
            or magic != 0x20B
            or entry != address
            or address != 4096
            or flags != 0x60000020
            or not 0 < virtual <= raw
        ):
            raise ValueError(
                "expected one executable read-only section with dispatch first"
            )
    return data[offset : offset + (virtual if linked else raw)]


def render(name, data):
    digest = hashlib.sha256(data).hexdigest()
    print(name, len(data), digest)
    if digest != DIGESTS[name]:
        raise ValueError(f"unexpected {name} bytes")
    lines = [
        ", ".join(f"0x{x:02x}" for x in data[i : i + 16])
        for i in range(0, len(data), 16)
    ]
    return (
        f"pub fn {name}() -> Vec<u8> {{\n    vec![\n        "
        + ",\n        ".join(lines)
        + ",\n    ]\n}\n"
    )


def read_routines(path):
    parts = path.read_text(encoding="utf8").split("pub fn ")[1:]
    routines = []
    for name, source in zip(DIGESTS, parts, strict=True):
        data = bytes(int(x, 16) for x in re.findall(r"0x([0-9a-f]{2})", source))
        if (
            not source.startswith(name + "()")
            or hashlib.sha256(data).hexdigest() != DIGESTS[name]
        ):
            raise ValueError(f"unexpected generated routine {name}")
        routines.append(data)
    return tuple(routines)


def link_runtime(source, work, *, unwind=False):
    if unwind:
        with (work / "offsets.inc").open("a", encoding="ascii") as include:
            include.write(".set CHECK_UNWIND, 1\n")
    clang = "x86_64-w64-mingw32-clang"
    for stem in ("dispatch", "prestart"):
        subprocess.run(
            [
                clang,
                "-c",
                "-x",
                "assembler",
                "-o",
                stem + ".o",
                source / (stem + ".S"),
            ],
            cwd=work,
            check=True,
        )
    flags = [
        "-c",
        "-O2",
        "-std=gnu11",
        "-ffreestanding",
        "-fno-builtin",
        "-nostdlib",
        "-fno-stack-protector",
        "-mno-stack-arg-probe",
        *(
            ["-fasynchronous-unwind-tables"]
            if unwind
            else ["-fno-asynchronous-unwind-tables", "-fno-unwind-tables"]
        ),
        "-fno-jump-tables",
        "-mgeneral-regs-only",
        "-masm=intel",
        "-Wall",
        "-Werror",
        "-I",
        ".",
        "-o",
        "emu.o",
    ]
    subprocess.run([clang, *flags, source / "emu.c"], cwd=work, check=True)
    for stem in ("dispatch", "prestart", "emu"):
        report = subprocess.check_output(
            ["llvm-readobj", "-r", stem + ".o"], cwd=work, text=True
        )
        section = None
        for line in report.splitlines():
            match = re.search(r"Section \(\d+\) (\S+) \{", line)
            if match:
                section = match[1]
            for kind in re.findall(r"IMAGE_REL_\w+", line):
                if stem != "prestart" and (
                    (kind == "IMAGE_REL_AMD64_REL32" and section == ".text")
                    or (
                        unwind
                        and section == ".pdata"
                        and kind == "IMAGE_REL_AMD64_ADDR32NB"
                    )
                ):
                    continue
                raise ValueError(f"unexpected {stem} relocation {kind} in {section}")

    subprocess.run(
        [
            "ld.lld.exe" if os.name == "nt" else "ld.lld",
            "-flavor",
            "link",
            "/nodefaultlib",
            "/entry:dispatch",
            "/subsystem:console",
            "/fixed",
            "/merge:.rdata=.text",
            "/out:emu.exe",
            "dispatch.o",
            "emu.o",
        ],
        cwd=work,
        check=True,
    )


def build(root):
    backend = root / "rattle/compiler/backend"
    source = root / "tools/windows/runtime"
    output = backend / "runtime_windows/src/blobs.rt"
    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp)
        offsets((backend / "object/src/windows.rt").read_text(encoding="utf8"), work)
        link_runtime(source, work, unwind=True)
        startup = text_section((work / "prestart.o").read_bytes(), linked=False)
        from unwind import linked, source_table

        runtime, records = linked((work / "emu.exe").read_bytes())
        table = source_table(runtime, records)

        body = (
            "// Copyright 2026 Anthropic PBC\n// Copyright 2026 TOS Network\n"
            "// SPDX-License-Identifier: Apache-2.0\n\n"
            + render("prestart", startup)
            + "\n"
            + render("system_call", runtime)
        )
        with output.open("xb") as dest:
            dest.write(body.encode())
        with output.with_name("unwind.rt").open("xb") as dest:
            dest.write(table.encode())
