# Copyright 2026 Anthropic PBC
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
# Modified by TOS Network in 2026.

import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory


class ReachTest(unittest.TestCase):
    def selected(self, text):
        library = Path(__file__).resolve().parent.parent
        with TemporaryDirectory() as tmp:
            project = Path(tmp) / "project"
            project.mkdir()
            (project / "Lib.antt").write_text(text, encoding="utf-8")
            out = Path(tmp) / "mathlib"
            out.mkdir()
            (out / "antt-project.json").symlink_to(library / "antt-project.json")
            subprocess.run(
                [sys.executable, library / "tools/reach.py", out, project], check=True
            )
            src = out / "src"
            return {
                file.relative_to(src).as_posix(): file.read_bytes()
                for file in src.rglob("*.antt")
            }

    def test_package_qualified_from_import(self):
        expected = self.selected("from mathlib.Core use Prelude.DecidableEq\n")
        self.assertIn("Core/Prelude.antt", expected)
        self.assertIn(b"pub mod Prelude\n", expected["Core.antt"])
        self.assertGreater(len(expected), 3)  # Also follow dependencies of Prelude.
        for statement in (
            "from package.mathlib.Core use Prelude.DecidableEq",
            "use package.mathlib.Core.Prelude.DecidableEq",
            "use package.mathlib.Core as C\nfrom C use Prelude.DecidableEq",
        ):
            with self.subTest(statement=statement):
                self.assertEqual(expected, self.selected(statement + "\n"))

    def test_comment_and_other_package_do_not_open_core(self):
        expected = self.selected("use mathlib.Core\n")
        self.assertNotIn("Core/Prelude.antt", expected)
        self.assertEqual(
            expected,
            self.selected(
                "use mathlib.Core\n"
                "-- from package.mathlib.Core use Prelude.DecidableEq\n"
                "from other.mathlib.Core use Prelude.DecidableEq\n"
            ),
        )


if __name__ == "__main__":
    unittest.main()
