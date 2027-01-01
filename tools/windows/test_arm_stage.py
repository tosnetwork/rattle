# Copyright 2026 TOS Network
"""Check the driver-only source projection used by the ARM64 bootstrap."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from arm_stage import stage_interpreter


class InterpreterTests(unittest.TestCase):
    def test_preserves_production_source(self):
        source = (
            Path(__file__).resolve().parents[2]
            / "rattle/compiler/interpreter/src/machine/memory.rt"
        )
        original = source.read_bytes().replace(b"\r\n", b"\n")
        prefix, marker, tests = original.partition(b"#[test]\n")
        self.assertEqual((marker + tests).count(b"#[test]\n"), 10)
        self.assertIn(b"pub(crate) fn find_exposed", prefix)
        with TemporaryDirectory() as tmp:
            copy = Path(tmp) / "memory.rt"
            copy.write_bytes(original)
            stage_interpreter(copy)
            self.assertEqual(copy.read_bytes(), prefix)
            for invalid in (
                prefix,
                original + b"fn live() {}\n",
                original.replace(marker, b"", 1),
            ):
                copy.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    stage_interpreter(copy)
                self.assertEqual(copy.read_bytes(), invalid)
