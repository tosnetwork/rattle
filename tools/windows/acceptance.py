# Copyright 2026 TOS Network
"""Exercise target selection and refusal of unsupported proofs on the experimental CLI."""

import subprocess
from pathlib import Path
from struct import unpack_from

from pe import check_image

BANK = Path("tests/first_programs/bank")
WINDOWS = "x86_64-windows"
DIALECT = b"#![dialect(Rust)]\n"


def bank_source(work):
    source = work / "bank/src/main.rt"
    source.parent.mkdir(parents=True)
    program = (BANK / "src/main.rt").read_bytes()
    if program.count(DIALECT) != 1:
        raise ValueError("bank dialect declaration changed")
    source.write_bytes(
        program.replace(DIALECT, DIALECT + b'#![targets("x86_64-windows")]\n')
    )
    return source


def reject(compiler, args, diagnostic, output, *, preserve):
    previous = b"existing output\n"
    output.write_bytes(previous)
    result = subprocess.run(
        [compiler, *args], check=False, capture_output=True, timeout=180
    )
    if result.returncode != 1 or diagnostic.encode() not in result.stderr:
        raise ValueError(f"unexpected result for {args}: {result!r}")
    if preserve:
        if output.read_bytes() != previous:
            raise ValueError(f"rejected invocation changed {output}")
    elif output.exists():
        raise ValueError(f"failed compilation left a stale {output}")
    print("Rejected", diagnostic, flush=True)


def check_failures(compiler, work, libraries, jobs):
    source = work / "invalid/src/main.rt"
    source.parent.mkdir(parents=True)
    output = work / "invalid/result.exe"
    common = [
        "--target",
        WINDOWS,
        "--crate-name",
        "sample",
        "--output",
        output.as_posix(),
    ]
    entry = f"sample={source.as_posix()},core,std"
    source.write_bytes(b'#![targets("x86_64-windows")]\nfn main() {}\n')
    reject(
        compiler, ["build", *common, entry], "needs `--unproved`", output, preserve=True
    )
    original = source.read_bytes()
    for option, target, step, params in [
        (
            "--imports-output",
            WINDOWS,
            "build",
            [
                "--unproved",
                "--threads",
                str(jobs),
                "--library-crates",
                "core,os,access,global,alloc,heap,std",
                *libraries,
                entry,
            ],
        ),
        ("--x86-64-output", "aarch64-linux", "compile", [source.as_posix()]),
    ]:
        for path, reason in [
            (source, "would overwrite an input"),
            (output, "both outputs are"),
        ]:
            reject(
                compiler,
                [
                    step,
                    "--target",
                    target,
                    "--crate-name",
                    "sample",
                    "--output",
                    output.as_posix(),
                    option,
                    path.as_posix(),
                    *params,
                ],
                reason,
                output,
                preserve=True,
            )
            if source.read_bytes() != original:
                raise ValueError(f"{option} changed the source")
    sibling = output.with_suffix(".whole")
    reject(
        compiler,
        [
            "compile",
            "--target",
            "aarch64-linux",
            "--crate-name",
            "sample",
            "--output",
            sibling.as_posix(),
            "--x86-64-output",
            output.with_suffix("").as_posix(),
            source.as_posix(),
        ],
        "both outputs are",
        sibling,
        preserve=True,
    )
    for step in ("contracts", "theorem", "typing", "verdict", "logic"):
        diagnostic = (
            "makes unproved executables only"
            if step in ("theorem", "verdict")
            else "has no steps that prove"
        )
        reject(compiler, [step, *common, entry], diagnostic, output, preserve=True)
    args = [
        "build",
        "--unproved",
        "--threads",
        str(jobs),
        *common,
        "--library-crates",
        "core,os,access,global,alloc,heap,std",
        *libraries,
        entry,
    ]
    source.write_bytes(b'#![targets("x86_64-linux")]\nfn main() {}\n')
    reject(
        compiler,
        args,
        "this crate doesn't support `x86_64-windows`",
        output,
        preserve=False,
    )
    source.write_bytes(
        b'#![targets("x86_64-windows")]\nfn main() { let x: i32 = "bad"; }\n'
    )
    reject(compiler, args, "expected `i32`, found `&str`", output, preserve=False)


def check_tls_index(image):
    """Require the DWORD normalization in images linked by our compiler."""
    pe = unpack_from("<I", image, 60)[0]
    entry = unpack_from("<I", image, pe + 40)[0]
    # call [r15+160], mov eax,eax, cmp eax,64, jae failed, then two stores.
    if image[entry + 50 : entry + 81] != bytes.fromhex(
        "41ff97a0000000 89c0 83f840 0f8364030000 498947f8 6548891cc580140000"
    ):
        raise ValueError("unexpected TlsAlloc index handling")


def check_linked_runtime(image, routines):
    """Match both routines in the checked five-section PE layout."""
    check_image(image, require_manifest=True)
    check_tls_index(image)
    pe = unpack_from("<I", image, 60)[0]
    entry = unpack_from("<I", image, pe + 40)[0]
    size, offset = unpack_from("<II", image, pe + 24 + 240 + 40 + 16)
    startup, dispatch = routines
    start = entry + 7
    if start + len(startup) > offset + size or not image.startswith(startup, start):
        raise ValueError("unexpected linked startup")
    found = image.find(dispatch, offset, offset + size)
    if found < 0 or found != image.rfind(dispatch, offset, offset + size):
        raise ValueError("expected one linked dispatch routine")
    return start, found


def check_mutations(program, routines):
    """Check layout rejection using a real linked bank, without executing mutations."""

    image = program.read_bytes()
    positions = check_linked_runtime(image, routines)
    for name, routine, start in zip(
        ("startup", "dispatch"), routines, positions, strict=True
    ):
        changed = bytearray(image)
        changed[start + len(routine) - 1] ^= 1
        check_image(changed)
        check_tls_index(changed)
        try:
            check_linked_runtime(changed, routines)
        except ValueError:
            print("Rejected altered", name, flush=True)
        else:
            raise ValueError(f"accepted altered {name}")
    unnormalized = bytearray(image)
    entry = unpack_from("<I", image, unpack_from("<I", image, 60)[0] + 40)[0]
    unnormalized[entry + 57 : entry + 59] = b"\x90\x90"
    check_image(unnormalized)
    try:
        check_tls_index(unnormalized)
    except ValueError:
        print("Rejected missing TlsAlloc index normalization", flush=True)
    else:
        raise ValueError("accepted missing TlsAlloc index normalization")
    # The experimental linker emits a 64-byte DOS header and a 240-byte PE32+ header.
    opt = 64 + 24
    sections = opt + 240
    imports = unpack_from("<I", image, sections + 3 * 40 + 20)[0]
    cases = [
        (68, "x64 COFF header", 1),
        (opt + 19, "entry point", 0x80),
        (opt + 112 + 5 * 8, "unexpected directory 5", 1),
        (sections + 40 + 39, "section permissions", 0x80),
        (sections + 3 * 40 + 20, "noncontiguous sections", 1),
        (imports + 16, "IAT copy", 1),
        (opt + 112 + 2 * 8, "resource directory", 1),
        (sections + 4 * 40 + 39, "section permissions", 0x80),
        (len(image) - 4096 + 88, "manifest resource", 1),
    ]
    for offset, expected, mask in cases:
        altered = bytearray(image)
        altered[offset] ^= mask
        try:
            check_image(altered)
        except ValueError as error:
            if str(error) != expected:
                raise
        else:
            raise ValueError(f"missed mutation of {expected}")
    print("Rejected", len(cases), "PE layout mutations", flush=True)
