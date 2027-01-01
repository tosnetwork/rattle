# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Compare the native ARM64 command against checked-in Linux program fixtures."""

import argparse
import hashlib
import struct
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

MODES = {"Dev": [], "Baseline": ["--baseline"], "O3": ["-O3"]}
# The six PANICKED targets in tests/first_programs. The source path in
# each Linux transcript is relative to the isolated case directory here.
PANICS = {
    "bowling_night": (
        "50:37",
        "index out of bounds: the len is 18 but the index is 18",
    ),
    "dungeon_crawl": ("36:23", "attempt to subtract with overflow"),
    "grocery_receipt": (
        "31:29",
        "index out of bounds: the len is 3 but the index is 3",
    ),
    "matrix_product": ("47:17", "index out of bounds: the len is 2 but the index is 2"),
    "meter_ring_buffer": ("75:31", "attempt to subtract with overflow"),
    "weekly_timesheet": (
        "47:49",
        'called `Result::unwrap()` on an `Err` value: "no colon in 14.30"',
    ),
}
ERRORS = ("empty_match", "main", "syntax")


# TestBackend.ps1 at 8d3ca7598, Test-Upstream. The sixteenth program
# (slots/large_elements) is included in the complete slots group below.
# None explicitly requires empty stdout. Missing files are never optional.
BACKEND = {
    "arrays/filled/src/main.rt": "arrays/filled/stdout",
    "dialect/dyn_bindings/src/main.rt": None,
    "dialect/raw_writes/src/main.rt": None,
    "language/plain_drops/bounds.rt": None,
    "language/plain_drops/projected.rt": None,
    "language/hidden/copied/src/main.rt": None,
    "language/hidden/copy_brings_drop/src/main.rt": None,
    "language/hidden/families/src/main.rt": None,
    "language/hidden/held/src/main.rt": None,
    "language/hidden/stores/src/main.rs": "language/hidden/stores/expected.txt",
    "library/formatting/arguments/forwarding.rt": "library/formatting/arguments/forwarding.stdout",
    "library/simd/faithful.rt": None,
    "library/simd/integers.rt": None,
    "library/traits/constants.rt": None,
    "library/trees/long_lawful_array.rt": None,
}


MIXED_OVERFLOWS = {
    "library/integers/mixed_signs/add_signed_above",
    "library/integers/mixed_signs/add_signed_below",
    "library/integers/mixed_signs/add_unsigned_above",
    "library/integers/mixed_signs/sub_signed_above",
    "library/integers/mixed_signs/sub_signed_below",
    "library/integers/mixed_signs/sub_unsigned_below",
}


def backend_cases(tests):
    for source, output in BACKEND.items():
        yield (
            source.rsplit(".", 1)[0],
            tests / source,
            tests / output if output else None,
        )
    for group, count in (("integers", 23), ("slots", 3), ("sorting", 3)):
        folder = tests / "library" / group
        sources = sorted(
            p
            for p in folder.rglob("*")
            if p.suffix in {".rt", ".rs"} and p.name != "lib.rt"
        )
        if len(sources) != count:
            raise ValueError(f"review the {group} inventory")
        for src in sources:
            name = src.relative_to(tests).with_suffix("").as_posix()
            yield (
                name,
                src,
                None if name in MIXED_OVERFLOWS else src.with_suffix(".stdout"),
            )


def cases(tests):
    programs = sorted((tests / "first_programs").glob("*/src/main.rt"))
    if len(programs) != 26:
        raise ValueError("review the first_programs inventory")
    marked = {
        src.parent.parent.name
        for src in programs
        if "status = PANICKED"
        in (src.parent.parent / "BUILD.bazel").read_text(encoding="utf-8")
    }
    if marked != PANICS.keys():
        raise ValueError("review the expected panic transcripts")
    for src in programs:
        folder = src.parent.parent
        yield folder.name, src, folder / "expected.txt"
    yield from backend_cases(tests)
    for name in ERRORS:
        src = tests / "errors" / (name + ".rt")
        yield "errors/" + name, src, src.with_suffix(".stderr")


def target_source(data):
    # Replace a blank line after the license so diagnostic locations stay intact.
    header, sep, rest = data.partition(b"\n\n")
    if not sep or not all(line.startswith(b"//") for line in header.splitlines()):
        raise ValueError("expected a comment header and a blank line")
    return header + b'\n#![targets("aarch64-windows")]\n' + rest


def check_image(data):
    if len(data) < 64 or data[:2] != b"MZ":
        raise ValueError("missing DOS header")
    pe = struct.unpack_from("<I", data, 60)[0]
    if (
        pe < 64
        or pe + 44 > len(data)
        or data[pe : pe + 6] != b"PE\0\0\x64\xaa"
        or data[pe + 24 : pe + 26] != b"\x0b\x02"
        or not any(data[pe + 40 : pe + 44])
    ):
        raise ValueError("expected an ARM64 PE32+ executable with an entry point")


def check_build(result, image, diagnostic):
    if diagnostic is not None:
        if (
            result.returncode != 1
            or result.stdout
            or result.stderr != diagnostic
            or image.exists()
        ):
            raise ValueError(f"expected exact rejection, got {result!r}")
    elif result.returncode or result.stdout:
        raise ValueError(f"build failed: {result!r}")
    else:
        check_image(image.read_bytes())


def check_run(name, result, expected):
    status, diagnostic = 0, b""
    if name == "library/integers/methods" or name in MIXED_OVERFLOWS:
        status = 132
        diagnostic = b"panicked: a strict operation overflowed\n"
    elif name in PANICS:
        location, message = PANICS[name]
        status = 132
        diagnostic = f"panicked at main.rt:{location}:\n{message}\n".encode()
    if (
        result.returncode != status
        or result.stderr != diagnostic
        or result.stdout != expected
    ):
        raise ValueError(f"expected {expected!r}, got {result!r}")


def build(compiler, src, work, mode):
    (work / src.name).write_bytes(
        target_source(src.read_bytes().replace(b"\r\n", b"\n"))
    )
    return subprocess.run(
        [
            compiler,
            "build",
            "--unproved",
            "--threads",
            "4",
            "--crate-name",
            "probe",
            *MODES[mode],
            f"probe={src.name},core,std",
            "--output",
            "probe.exe",
        ],
        check=False,
        cwd=work,
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=300,
    )


def verify_case(compiler, mode, name, src, oracle):
    expected = b"" if oracle is None else oracle.read_bytes().replace(b"\r\n", b"\n")
    negative = oracle is not None and oracle.suffix == ".stderr"
    with TemporaryDirectory() as temp:
        work = Path(temp)
        image = work / "probe.exe"
        result = build(compiler, src, work, mode)
        check_build(result, image, expected if negative else None)
        if not negative:
            run = subprocess.run(
                [image],
                check=False,
                cwd=work,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=60,
            )
            check_run(name, run, expected)
        print("verified", hashlib.sha256(expected).hexdigest(), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("tests", type=Path)
    args = parser.parse_args()
    if sys.platform != "win32":
        raise SystemExit("Windows required to run the ARM64 corpus")
    compiler = args.compiler.resolve(strict=True)
    check_image(compiler.read_bytes())
    failures = []
    for mode in MODES:
        for name, src, oracle in cases(args.tests):
            print(mode, name, flush=True)
            try:
                verify_case(compiler, mode, name, src, oracle)
            except (ValueError, OSError, subprocess.TimeoutExpired) as error:
                failures.append(f"{mode}/{name}")
                print(f"failed {mode}/{name}: {error}", file=sys.stderr, flush=True)
    if failures:
        raise SystemExit("ARM64 corpus failed: " + ", ".join(failures))


if __name__ == "__main__":
    main()
