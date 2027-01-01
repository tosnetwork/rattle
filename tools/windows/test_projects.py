# Copyright 2026 TOS Network
"""Validate project fixture selection and diagnostic failure handling."""

import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from projects import DIAGNOSTICS, PROGRAMS, inputs, verify

TESTS = Path(__file__).resolve().parents[2] / "rattle/tests"


class ProjectTests(unittest.TestCase):
    def test_selection(self):
        self.assertEqual(len(set(PROGRAMS)), 26)
        self.assertEqual(len(set(DIAGNOSTICS)), 15)
        self.assertTrue(set(PROGRAMS).isdisjoint(DIAGNOSTICS))
        with TemporaryDirectory() as root:
            args, _, _ = inputs(
                TESTS / "language/macros/variables/src/main.rt", False, Path(root)
            )
            self.assertIn("variables/EMPTY=", args)
            self.assertIn('variables/GREETING=a "b" = c', args)

    def test_refusal(self):
        src = TESTS / "language/errors/macro_contracts.rt"
        output = src.with_suffix(".stderr").read_bytes()

        def check(code, message, leftover=False):
            with (
                TemporaryDirectory() as tmp,
                patch(
                    "projects.subprocess.run",
                    return_value=subprocess.CompletedProcess([], code, stderr=message),
                ),
            ):
                root = Path(tmp)
                if leftover:
                    (root / "baseline.exe").touch()
                verify("unused", "x86_64-linux", [], src, True, root)

        check(1, output)
        with self.assertRaises(ValueError):
            check(1, output.splitlines()[0])
        with self.assertRaises(ValueError):
            check(1, output, True)
        with self.assertRaises(ValueError):
            check(2, output)
