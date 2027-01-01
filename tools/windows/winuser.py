# Copyright 2026 TOS Network
"""Audit the experimental x64 runtime against Foundation's WinUser model."""

import argparse
import hashlib
import json
import re
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from heap_cases import CASES
from pe import check_image, require

HERE = Path(__file__).resolve().parent
SOURCE = HERE / "port/rattle/compiler/backend/object/src/windows.rt"
# rattle-foundation/rattle b52d69f191, win-model/win-user/antt/WinUser
TREE = "d60097579825a2f62840b0d7fde15ff09d5e4227"
DLLS = {
    "kernel32.dll": "kernel32",
    "api-ms-win-core-synch-l1-2-0.dll": "synch",
    "bcryptprimitives.dll": "bcryptprimitives",
}
GAPS = frozenset(
    [
        "AcquireSRWLockExclusive",
        "AcquireSRWLockShared",
        "CommandLineToArgvW",
        "DeleteFileW",
        "ExitThread",
        "GetComputerNameA",
        "GetCurrentThreadId",
        "GetProcAddress",
        "GlobalMemoryStatusEx",
        "LoadLibraryA",
        "MultiByteToWideChar",
        "ReleaseSRWLockExclusive",
        "ReleaseSRWLockShared",
        "RemoveDirectoryW",
        "SetConsoleCP",
        "SetConsoleOutputCP",
        "SetEndOfFile",
        "TlsAlloc",
        "VirtualProtect",
        "VirtualQuery",
        "WideCharToMultiByte",
    ]
)


def inventory():
    source = SOURCE.read_text(encoding="utf-8")
    require(
        hashlib.sha256(source.encode()).hexdigest()
        == "a16e6774e9e8b92bd78ff32b89cc36960d1c1d1f904ef552a65db836fca19bd6",
        "review the changed x64 imports",
    )
    dlls = re.findall(r'"([\w.-]+\.dll)"', source)
    entries = re.findall(r'\(([0-9]+), "([A-Za-z0-9_]+)"\)', source)
    return {
        8 * (i + int(d)): (dlls[int(d)].lower(), name)
        for i, (d, name) in enumerate(entries)
    }


def extract(data, *, heap_api=False):
    slots = check_image(data)
    # check_image fixes the PE offset at 64 and the optional header at 88.
    entry = unpack_from("<I", data, 88 + 16)[0]
    writable = unpack_from("<I", data, 88 + 240 + 80 + 12)[0]
    iat = unpack_from("<I", data, 88 + 112 + 12 * 8)[0]
    expected = inventory()
    if heap_api:
        # The fixture has a separate import descriptor after the runtime.
        expected[512] = ("kernel32.dll", "VirtualAlloc")
        expected[520] = ("kernel32.dll", "VirtualFree")
    require(
        {rva - iat: pair for rva, pair in slots.items()} == expected,
        "unexpected import slots",
    )
    require(entry + 223 <= writable, "allocation outside text")
    require(
        data[entry : entry + 3] == bytes.fromhex("488d0d")
        and data[entry + 7 : entry + 11] == bytes.fromhex("4c8d7910")
        and entry + 7 + unpack_from("<i", data, entry + 3)[0] + 16 == iat,
        "IAT base",
    )
    block = data[entry + 200 : entry + 223]
    require(
        block[:3] == bytes.fromhex("31c9ba")
        and block[7:9] == bytes.fromhex("41b8")
        and block[13:15] == bytes.fromhex("41b9")
        and block[19:] == bytes.fromhex("41ff5708"),
        "stack allocation instructions",
    )
    args = tuple(unpack_from("<I", block, i)[0] for i in (3, 9, 15))
    require(args == (67108864, 0x3000, 4), "unexpected main stack arguments")
    return args


def claims(args, *, extended=False):
    size, flags, protection = args
    source = """-- Copyright 2026 TOS Network
from WinUser.Api use Api, Dll
from WinUser.Rows use row
from WinUser.Signature use Arg
from WinUser.Check use paramsFit, paramFits
from WinUser.Bytes use has
from std.List use List, [], ◌∷◌
from std.Path use refl, ◌≡◌
from std.Bool use true, false

"""
    for offset, (dll, name) in inventory().items():
        if name in GAPS:
            continue
        source += f"""
slot{offset} : (row Api.{name}).dll ≡ Dll.{DLLS[dll]}
unfolding row
slot{offset} = refl
"""
    for label, kind, expected in (
        ("stack", flags, "true"),
        ("topDown", 0x103000, "true" if extended else "false"),
        ("commitOnly", 0x1000, "false"),
    ):
        source += f"""
abbrev {label}Args : List Arg
{label}Args = [ Arg.null, Arg.num {size}, Arg.num {kind}, Arg.num {protection} ]

{label}Fits : paramsFit [] {label}Args (row Api.VirtualAlloc).params {label}Args ≡ {expected}
unfolding row paramsFit paramFits has
{label}Fits = refl
"""
    return source


def observe_stack(args):
    """Exercise the decoded request in the Windows checker process."""
    import ctypes as c

    require(
        sys.platform == "win32" and c.sizeof(c.c_void_p) == 8, "requires 64-bit Windows"
    )
    kernel = c.WinDLL("kernel32.dll", use_last_error=True)
    allocate = kernel.VirtualAlloc
    allocate.argtypes = [c.c_void_p, c.c_size_t, c.c_uint32, c.c_uint32]
    allocate.restype = c.c_void_p
    release = kernel.VirtualFree
    release.argtypes = [c.c_void_p, c.c_size_t, c.c_uint32]
    release.restype = c.c_int32
    base = allocate(None, *args)
    if not base:
        raise c.WinError(c.get_last_error())
    result = release(base, 0, 0x8000)
    if not result:
        raise c.WinError(c.get_last_error())
    return base, result & 0xFFFFFFFF


def replay(args, observation):
    """Use the pinned Tests module's event constructors and reduction rules."""
    size, flags, protection = args
    base, result = observation
    require(0 < base < 2**64 and 0 < result < 2**32, "invalid stack observation")
    return f"""
-- Copyright 2026 TOS Network
abbrev stackRequest : ℕ → List Event
stackRequest address =
    call Api.VirtualAlloc [ Arg.null, a {size}, a {flags}, a {protection} ] (gives address [])

stackReplay :
    verdicts [
      [ stackRequest {base}, free {base} {result} ],
      [ stackRequest {base + 4096} ],
      [ stackRequest {base}, stackRequest {base} ],
      [ stackRequest {base}, free {base + 4096} {result} ],
      [ stackRequest {base}, free {base} {result}, free {base} {result} ]
    ] ≡ [ allowed, impossible Impossible.notNew, impossible Impossible.notNew,
          impossible Impossible.outcome, undefined Undefined.notOwned ]
unfolding model
stackReplay = refl
"""


def heap_replay(observations):
    """Each probe owns a fresh mapping and releases it before the next probe."""
    source = "\n-- Copyright 2026 TOS Network\n"
    for i, ((_, size, flags), (base, result)) in enumerate(
        zip(CASES, observations, strict=True)
    ):
        require(
            0 < base <= 2**64 - size and 0 < result < 2**32, "invalid heap observation"
        )
        source += f"""
abbrev heapRequest{i} : ℕ → List Event
heapRequest{i} address =
    call Api.VirtualAlloc [ Arg.null, a {size}, a {flags}, a 4 ] (gives address [])

heapReplay{i} :
    verdicts [
      [ heapRequest{i} {base}, free {base} {result} ],
      [ heapRequest{i} {base + 4096} ],
      [ heapRequest{i} {base}, alloc 1 {base + 65536} ],
      [ heapRequest{i} {base}, free {base + 4096} {result} ],
      [ heapRequest{i} {base}, free {base} {result}, free {base} {result} ]
    ] ≡ [ allowed, impossible Impossible.notNew, impossible Impossible.notNew,
          impossible Impossible.outcome, undefined Undefined.notOwned ]
unfolding model
heapReplay{i} = refl
"""
    return source


def project(repository, root, args, observation=None, *, heap=None):
    raw = subprocess.check_output(
        [
            "git",
            "--no-replace-objects",
            "-c",
            "core.autocrlf=false",
            "archive",
            "--format=zip",
            TREE,
        ],
        cwd=repository,
    )
    src = root / "src"
    src.mkdir()
    with ZipFile(BytesIO(raw)) as archive:
        for name in archive.namelist():
            require(re.fullmatch(r"[A-Za-z]+\.antt", name), "unexpected model path")
            (src / name).write_bytes(archive.read(name))
    with (src / "Lib.antt").open("ab") as library:
        library.write(b"\npub mod Linked\n")
    if heap is not None:
        # Only in the second disposable project. Keep the original model run
        # independent, including its refusal of MEM_TOP_DOWN.
        rows = src / "Rows.antt"
        original = rows.read_bytes()
        before = b"Param.null, quad, Param.oneOf [ 0x3000 ], Param.oneOf [ 4 ]"
        require(original.count(before) == 1, "unexpected VirtualAlloc row")
        after = before.replace(b"0x3000", b"0x3000, 0x103000")
        rows.write_bytes(
            b"-- TOS Network modified VirtualAlloc flags for heap replay.\n"
            + original.replace(before, after)
        )
        with (src / "Tests.antt").open("ab") as tests:
            tests.write(heap_replay(heap).encode())
    (src / "Linked.antt").write_bytes(claims(args, extended=heap is not None).encode())
    if observation is not None:
        with (src / "Tests.antt").open("ab") as tests:
            tests.write(replay(args, observation).encode())
    manifest = {
        "name": "WinUser",
        "mounts": {
            "std": "../../../antt/lib",
            "native": "../../../antt/lib/native",
        },
        "native-extensions": ["nat"],
    }
    (root / "antt-project.json").write_text(json.dumps(manifest), encoding="utf-8")


def run(repository, antt, images, native_stack=False, native_heap=False):
    args = [extract(path.read_bytes()) for path in images]
    require(args and all(a == args[0] for a in args), "inconsistent stack setup")
    with TemporaryDirectory(dir=HERE) as td:
        root = Path(td)
        observation = observe_stack(args[0]) if native_stack else None
        project(repository, root, args[0], observation)
        subprocess.run(
            [antt, "check", "-j", "3", "--no-cache", "src"], cwd=root, check=True
        )
    if native_stack:
        print(
            "WinUser accepted the native stack probe and classified four altered traces"
        )
    if native_heap:
        with TemporaryDirectory(dir=HERE) as td:
            root = Path(td)
            probes = [observe_stack((size, kind, 4)) for _, size, kind in CASES]
            project(repository, root, args[0], heap=probes)
            subprocess.run(
                [antt, "check", "-j", "3", "--no-cache", "src"], cwd=root, check=True
            )
        print("TOS extended WinUser accepted", len(probes), "heap probes in Python")
    print("WinUser direct import audit only. Unmodeled:", *sorted(GAPS))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repository", type=Path, default=Path.cwd())
    parser.add_argument("--antt", type=Path, required=True)
    parser.add_argument("--native-stack", action="store_true")
    parser.add_argument("--native-heap", action="store_true")
    parser.add_argument("images", type=Path, nargs="+")
    options = parser.parse_args()
    run(
        options.repository,
        options.antt.resolve(strict=True),
        options.images,
        options.native_stack,
        options.native_heap,
    )
