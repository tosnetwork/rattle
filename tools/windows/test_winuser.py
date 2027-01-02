# Copyright 2026 TOS Network
"""Check direct import coverage and exercise mutations on a linked x64 PE."""

import os
import subprocess
import unittest
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory
from unittest.mock import patch

from acceptance import check_runtime_imports
from winuser import GAPS, HERE, claims, extract, inventory, observe_stack, project


class CoverageTests(unittest.TestCase):
    @patch("winuser.sys.platform", "linux")
    def test_native_guard(self):
        with self.assertRaisesRegex(ValueError, "requires 64-bit Windows"):
            observe_stack((67108864, 0x3000, 4))

    def test_runtime_prefix(self):
        iat = 4096
        slots = {iat + n: pair for n, pair in inventory().items()}
        slots[iat + 512] = ("kernel32.dll", "VirtualAlloc")
        check_runtime_imports(slots, iat)
        for offset in (55 * 8, 59 * 8, 61 * 8, 63 * 8):
            with (
                self.subTest(offset=offset),
                self.assertRaisesRegex(ValueError, "unexpected runtime import order"),
            ):
                check_runtime_imports({**slots, iat + offset: slots[iat]}, iat)

    def test_partition(self):
        slots = inventory()
        names = {name for dll, name in slots.values()}
        self.assertEqual(len(slots), 60)
        self.assertEqual(len(names), 60)
        self.assertEqual(slots[8], ("kernel32.dll", "VirtualAlloc"))
        self.assertEqual(len(GAPS), 21)
        self.assertLessEqual(GAPS, names)
        source = claims((67108864, 0x3000, 4))
        for offset, (_, name) in slots.items():
            self.assertEqual(
                f"slot{offset} : (row Api.{name}).dll" in source, name not in GAPS
            )
        self.assertEqual(source.count(".dll ≡ Dll."), 39)

    @unittest.skipUnless(os.environ.get("WINUSER_IMAGE"), "requires a linked x64 PE")
    def test_mutations(self):
        data = Path(os.environ["WINUSER_IMAGE"]).read_bytes()
        self.assertEqual(extract(data), (67108864, 0x3000, 4))
        entry = unpack_from("<I", data, 104)[0]
        raw = unpack_from("<I", data, 88 + 240 + 120 + 20)[0]
        changes = {
            data.index(b"VirtualAlloc\0", raw): "unexpected import slots",
            data.index(b"TlsAlloc\0", raw): "unexpected import slots",
            data.lower().index(b"kernel32.dll\0", raw): "unexpected import slots",
            entry + 3: "IAT base",
            entry + 10: "IAT base",
            entry + 200: "stack allocation instructions",
            entry + 203: "unexpected main stack arguments",
            entry + 209: "unexpected main stack arguments",
            entry + 215: "unexpected main stack arguments",
            entry + 222: "stack allocation instructions",
        }
        for at, reason in changes.items():
            with self.subTest(at=at):
                changed = bytearray(data)
                changed[at] ^= 1
                with self.assertRaisesRegex(ValueError, reason):
                    extract(changed)

    @unittest.skipUnless(
        os.environ.get("WINUSER_ANTT"), "requires AnTT and the pinned model tree"
    )
    def test_model_refuses_wrong_dll(self):
        checker = Path(os.environ["WINUSER_ANTT"]).resolve(strict=True)
        with TemporaryDirectory(dir=HERE) as td:
            root = Path(td)
            project(Path.cwd(), root, (67108864, 0x3000, 4))
            linked = root / "src/Linked.antt"
            source = linked.read_bytes()
            before = b"Api.VirtualAlloc).dll " + "≡".encode() + b" Dll.kernel32"
            self.assertEqual(source.count(before), 1)
            linked.write_bytes(
                source.replace(before, before.replace(b"kernel32", b"synch"))
            )
            result = subprocess.run(
                [checker, "check", "-j", "3", "--no-cache", "src"],
                cwd=root,
                capture_output=True,
                check=False,
            )
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"TypeMismatch: in `slot8`", result.stdout)

    @unittest.skipUnless(
        os.environ.get("WINUSER_ANTT"), "requires AnTT and the pinned model tree"
    )
    def test_stack_replay(self):
        checker = Path(os.environ["WINUSER_ANTT"]).resolve(strict=True)
        args = (67108864, 0x3000, 4)
        for base, expected in ((0x20000000, 0), (0x20001000, 1)):
            with self.subTest(base=base), TemporaryDirectory(dir=HERE) as td:
                root = Path(td)
                project(Path.cwd(), root, args, (base, 1))
                result = subprocess.run(
                    [checker, "check", "-j", "3", "--no-cache", "src"],
                    cwd=root,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(result.returncode, expected, result.stdout[-1000:])
                if expected:
                    self.assertIn(b"TypeMismatch: in `stackReplay`", result.stdout)

    @unittest.skipUnless(os.environ.get("WINUSER_ANTT"), "requires pinned WinUser")
    def test_heap_replay(self):
        from heap_cases import CASES

        checker = Path(os.environ["WINUSER_ANTT"]).resolve(strict=True)
        for base, expected in ((0x20000000, 0), (0x20001000, 1)):
            with self.subTest(base=base), TemporaryDirectory(dir=HERE) as td:
                root = Path(td)
                probes = [(0x20000000, 1)] * len(CASES)
                probes[1] = (base, 1)
                project(Path.cwd(), root, (67108864, 0x3000, 4), heap=probes)
                result = subprocess.run(
                    [checker, "check", "-j", "3", "--no-cache", "src"],
                    cwd=root,
                    capture_output=True,
                    check=False,
                )
                self.assertEqual(result.returncode, expected, result.stdout[-1400:])
                if expected:
                    self.assertIn(b"TypeMismatch: in `heapReplay1`", result.stdout)
