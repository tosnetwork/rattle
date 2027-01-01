# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from arm_corpus import cases, check_build, check_image, check_run, target_source


class ArmCorpusTests(unittest.TestCase):
    def test_inventory_and_lines(self):
        inventory = list(cases(Path(__file__).resolve().parents[2] / "rattle/tests"))
        self.assertEqual(len(inventory), 73)
        self.assertEqual(len({name for name, _, _ in inventory}), 73)
        self.assertEqual(sum(out is None for _, _, out in inventory), 18)
        for name, src, expected in inventory:
            with self.subTest(name=name):
                data = src.read_bytes().replace(b"\r\n", b"\n")
                result = target_source(data)
                self.assertEqual(result.count(b"\n"), data.count(b"\n"))
                self.assertEqual(result.count(b'#![targets("aarch64-windows")]'), 1)
                if expected is not None:
                    self.assertTrue(expected.is_file())

    def test_nested_integer_programs(self):
        root = Path(__file__).resolve().parents[2] / "rattle/tests"
        mixed = root / "library/integers/mixed_signs"
        seen = {
            src: (name, oracle)
            for name, src, oracle in cases(root)
            if src.parent == mixed
        }
        self.assertEqual(set(seen), set(mixed.glob("*.rs")))
        self.assertEqual(len(seen), 7)
        for src, (name, oracle) in seen.items():
            if src.stem == "fitting":
                self.assertEqual(oracle, mixed / "fitting.stdout")
            else:
                self.assertIsNone(oracle)
                check_run(
                    name,
                    subprocess.CompletedProcess(
                        [], 132, b"", b"panicked: a strict operation overflowed\n"
                    ),
                    b"",
                )
                with self.assertRaises(ValueError):
                    check_run(name, subprocess.CompletedProcess([], 0, b"", b""), b"")

    def test_silent_program_and_strict_overflow(self):
        silent = subprocess.CompletedProcess([], 0, b"", b"")
        check_run("library/simd/faithful", silent, b"")
        with self.assertRaises(ValueError):
            check_run("library/integers/methods", silent, b"")
        failure = subprocess.CompletedProcess(
            [], 132, b"result", b"panicked: a strict operation overflowed\n"
        )
        check_run("library/integers/methods", failure, b"result")
        with self.assertRaises(ValueError):
            check_run("library/simd/faithful", failure, b"result")
        with self.assertRaises(ValueError):
            check_run(
                "library/simd/faithful",
                subprocess.CompletedProcess([], 0, b"extra", b""),
                b"",
            )

    def test_rejection_needs_diagnostic_and_no_image(self):
        with TemporaryDirectory() as folder:
            image = Path(folder) / "probe.exe"
            result = subprocess.CompletedProcess([], 1, b"", b"bad type")
            check_build(result, image, b"bad type")
            with self.assertRaises(ValueError):
                check_build(result, image, b"missing file")
            image.touch()
            with self.assertRaises(ValueError):
                check_build(result, image, b"bad type")

    def test_panic_is_not_any_abnormal_exit(self):
        text = b"panicked at main.rt:36:23:\nattempt to subtract with overflow\n"
        result = subprocess.CompletedProcess([], 132, b"output", text)
        check_run("dungeon_crawl", result, b"output")
        for code, out, err in [
            (1, b"output", text),
            (132, b"", text),
            (132, b"output", text.replace(b"36:", b"37:")),
        ]:
            with self.assertRaises(ValueError):
                check_run(
                    "dungeon_crawl",
                    subprocess.CompletedProcess([], code, out, err),
                    b"output",
                )
        with self.assertRaises(ValueError):
            check_run("bank", result, b"output")

    def test_reject_wrong_machine_or_entry(self):
        image = bytearray(108)
        image[:2] = b"MZ"
        image[60] = 64
        image[64:70] = b"PE\0\0\x64\xaa"
        image[88:90] = b"\x0b\x02"
        image[104] = 1
        check_image(image)
        for offset in [0, 60, 64, 69, 89, 104]:
            bad = image.copy()
            bad[offset] ^= 1
            with self.assertRaises(ValueError):
                check_image(bad)
