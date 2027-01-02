# Copyright 2026 TOS Network
"""Byte comparison regressions for Windows ARM64 bootstrap outputs."""

import hashlib
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from arm_compare import CHUNK, compare, generations


class CompareTests(unittest.TestCase):
    def test_difference_and_truncation(self):
        with TemporaryDirectory() as td:
            left, right = Path(td) / "left", Path(td) / "right"
            data = b"A" * CHUNK + b"BC"
            left.write_bytes(data)
            right.write_bytes(data)
            self.assertEqual(compare(left, right), hashlib.sha256(data).hexdigest())
            for offset in (0, CHUNK - 1, CHUNK, CHUNK + 1):
                right.write_bytes(data[:offset] + b"X" + data[offset + 1 :])
                with self.assertRaisesRegex(ValueError, f"byte {offset}$"):
                    compare(left, right)
            right.write_bytes(data[:-1])
            for a, b in ((left, right), (right, left)):
                with self.assertRaisesRegex(ValueError, f"byte {CHUNK + 1}$"):
                    compare(a, b)

    def test_generations(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            folders = [root / "generation-2", root / "generation-3"]
            for folder in folders:
                for name, count in (("rattle_build", 42), ("rattle_arm64", 38)):
                    (folder / name).mkdir(parents=True)
                    (folder / f"{name}.exe").write_bytes(b"image")
                    for i in range(count):
                        (folder / name / f"unit{i}.mir").write_bytes(
                            b"" if i == 0 else b"unit"
                        )
            records = generations(*folders)
            self.assertEqual(len(records), 82)
            self.assertEqual(list(records), sorted(records))
            self.assertEqual(
                records["rattle_build/unit0.mir"], hashlib.sha256(b"").hexdigest()
            )
            extra = folders[1] / "extra"
            extra.touch()
            with self.assertRaises(ValueError):
                generations(*folders)
            extra.unlink()
            unit = folders[1] / "rattle_build/unit1.mir"
            unit.rename(unit.with_name("temporary")).rename(unit.with_name("Unit1.mir"))
            with self.assertRaises(ValueError):
                generations(*folders)
