# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Exercise the Linux benchmark runners without invoking a proof assistant."""

import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent


class RunnerTests(unittest.TestCase):
    def test_commented_where(self):
        with tempfile.TemporaryDirectory() as directory:
            source = Path(directory) / "example"
            source.write_text("data N : Type where -- example\n  z : N\n  s : N → N\n")
            result = subprocess.check_output(
                [sys.executable, HERE.parent / "workload/gen/copies.py", source, "2"],
                text=True,
                timeout=10,
            )
            self.assertIn("z·1 : N·1", result)
            self.assertIn("s·1 : N·1 → N·1", result)

    def test_writes(self):
        for name in ("run", "real", "run_negpath"):
            with self.subTest(name=name), tempfile.TemporaryDirectory() as directory:
                self.check_runner(name, Path(directory).resolve())

    def check_runner(self, name, root):
        tmp = root / "temp dir"
        tmp.mkdir()
        mock = root / "mock"
        mock.write_text(
            '#!/bin/bash\nif [[ -n "$BREAK" ]]; then mv "$BREAK" "$BREAK.saved" && mkdir "$BREAK"; fi\n'
        )
        mock.chmod(0o700)
        # Exercise the two runners that append from a different working directory.
        (root / "agda").mkdir()
        (root / "agda/base.agda").touch()
        args = {"run": [root], "real": [mock], "run_negpath": [root, tmp]}
        env = {"PATH": os.environ["PATH"], "TMPDIR": tmp.name}
        if name == "run":
            env["AGDA"] = str(mock)
        elif name == "run_negpath":
            env["CCTT"] = str(mock)

        def run(out, interrupt=False):
            result = subprocess.run(
                ["bash", HERE / f"{name}.sh", *args[name], out, "1"],
                check=False,
                cwd=root,
                env={**env, "BREAK": str(out) if interrupt else ""},
                text=True,
                capture_output=True,
                timeout=10,
            )
            self.assertEqual(list(tmp.iterdir()), [])
            return result

        for out in (root / "missing/out", Path("/dev/full"), root / "interrupted"):
            result = run(out, out.name == "interrupted")
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertNotIn("wrote ", result.stdout)
            self.assertIn(
                "cannot append" if out.name == "interrupted" else "cannot write",
                result.stderr,
            )

        out = root / "good"
        result = run(out)
        self.assertEqual(result.returncode, 0, result.stderr)
        lines = out.read_text().splitlines()
        self.assertGreater(len(lines), 1)
        for row in lines[1:]:
            fields = row.split("\t")
            self.assertEqual(len(fields), 10)
            self.assertEqual(fields[7], "0")
