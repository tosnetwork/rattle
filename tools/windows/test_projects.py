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

    def test_directory_argument(self):
        from corpus import observe

        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            for windows in (True, False):
                for enabled in (True, False):
                    work = root / f"scratch {windows} {enabled}"
                    image = root / "program.exe"
                    with patch(
                        "corpus.subprocess.run",
                        return_value=subprocess.CompletedProcess(
                            [], 0, stdout=b"", stderr=b""
                        ),
                    ) as invoke:
                        observe(image, work, windows, directory_arg=enabled)
                    command = invoke.call_args.args[0]
                    app = image.resolve() if windows else "/app"
                    directory = str(work.resolve()) if windows else "/work"
                    self.assertEqual(
                        command[-2:] if enabled else command[-1:],
                        [app, directory] if enabled else [app],
                    )
                    self.assertEqual(invoke.call_args.kwargs["cwd"], work)

    def test_directory_selection(self):
        from projects import DIRECTORY_CASES

        files = {
            src.relative_to(TESTS).as_posix()
            for src in (TESTS / "library").rglob("*.rt")
            if b"set_current_dir(env::args().nth(1).unwrap())" in src.read_bytes()
            or b"set_current_dir(std::env::args().nth(1).unwrap())" in src.read_bytes()
        }
        self.assertEqual(len(DIRECTORY_CASES), 10)
        self.assertEqual(set(DIRECTORY_CASES), files)
        self.assertTrue(files.isdisjoint(PROGRAMS + DIAGNOSTICS))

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

    def test_collect_both_modes_without_accepting_mismatches(self):
        from projects import LEVELS, OutputMismatch

        src = TESTS / "library/paths/flags.rt"
        with (
            TemporaryDirectory() as tmp,
            patch(
                "projects.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0),
            ),
            patch(
                "projects.observe",
                side_effect=[{"status": "timeout"}, {"exit": 0, "stdout": "wrong"}],
            ),
            self.assertRaises(OutputMismatch) as raised,
        ):
            verify(
                "unused", "x86_64-linux", [], src, False, Path(tmp), directory_arg=True
            )
        self.assertEqual([entry[1] for entry in raised.exception.args[0]], list(LEVELS))
