# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Exercise maintenance scripts only on disposable trees."""

import json
import os
import shutil
import subprocess
import sys
import unittest
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory

ANTT = Path(__file__).resolve().parent.parent


def run(folder, *args, **env):
    return subprocess.run(
        args,
        cwd=folder,
        env={**os.environ, **env},
        text=True,
        capture_output=True,
        check=False,
        timeout=10,
    )


class MaintenanceTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)

    def test_script_usage(self):
        for path in (
            "bench/cross/real.sh",
            "bench/cross/run.sh",
            "bench/cross/run_negpath.sh",
            "tools/second-reading/fresh.sh",
        ):
            for args in [(), ("one", "two")]:
                with self.subTest(path=path, args=args):
                    result = run(self.root, "bash", ANTT / path, *args)
                    self.assertEqual(result.returncode, 2, result.stderr)
                    self.assertIn(Path(path).name + " ", result.stdout)
                    self.assertNotIn("Copyright", result.stdout)
                    self.assertNotIn("SPDX", result.stdout)

    def test_parallel_arguments(self):
        runner = partial(
            run,
            self.root,
            sys.executable,
            "-B",
            ANTT / "tools/par-tests/par_tests.py",
            "run",
        )
        invalid = ["0", "-1", "+1", "²", "２", "", "1.5"]
        if 0 < getattr(sys, "get_int_max_str_digits", lambda: 0)() < 5000:
            invalid.append("9" * 5000)
        for args in [
            (),
            ("-list",),
            ("--help",),
            ("list", "--pool"),
            ("list", "--ignored"),
            ("list", "--without"),
            ("list", "--pool", "1", "--pool", "2"),
            *(("list", "--pool", n) for n in invalid),
        ]:
            with self.subTest(args=str(args)[:60]):
                result = runner(*args)
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("usage: par_tests.py run LIST", result.stderr)
                self.assertNotIn("Traceback", result.stderr)
        program = {
            "name": "stub",
            "shown": "stub",
            "program": sys.executable,
            "arguments": ["-c", "print('stub ran')"],
            "folder": str(self.root),
        }
        (self.root / "list").write_text(json.dumps([program]))
        for digits in ("1", "02"):
            with self.subTest(digits=digits):
                result = runner("list", "--pool", digits)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("stub ran", result.stdout)
                self.assertIn(
                    f"1 test programs, {int(digits)} at a time", result.stdout
                )

    def test_carry_flags(self):
        for kind, inputs, lib, names in [
            ("nat", ["Nat"], "native", ["Laws", "Nat"]),
            ("text", ["List", "List/Basic"], "native-text", ["TextLaws", "TextLemmas"]),
        ]:
            with self.subTest(tool=kind):
                project = self.root / f"{kind} project"
                for name in inputs:
                    source = Path(f"lib/src/{name}.antt")
                    (project / source).parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(ANTT / source, project / source)
                folder = project / "lib" / lib / "src"
                folder.mkdir(parents=True)
                files = [folder / f"{name}.antt" for name in names]
                script = ANTT / f"tools/carry-{kind}/carry_{kind}.py"

                carry = partial(run, self.root, sys.executable, "-B", script)

                for bad in ("--chek", "--chec", "--check=false"):
                    for args in [(bad, project), (project, bad)]:
                        with self.subTest(args=args):
                            for file in files:
                                file.write_bytes(b"stale\n")
                            result = carry(*args)
                            self.assertEqual(
                                [p.read_bytes() for p in files], [b"stale\n"] * 2
                            )
                            self.assertEqual(result.returncode, 2, result.stderr)
                for file in files:
                    file.write_bytes(b"stale\n")
                self.assertEqual(carry("--check", project).returncode, 1)
                self.assertEqual([p.read_bytes() for p in files], [b"stale\n"] * 2)
                result = carry(project)
                self.assertEqual(result.returncode, 0, result.stderr)
                generated = [p.read_bytes() for p in files]
                self.assertTrue(all(data and data != b"stale\n" for data in generated))
                modes = [(project, "--check"), ("--check", project)]
                if kind == "text":
                    modes.append(("--names", project, "--check"))
                for args in modes:
                    result = carry(*args)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual([p.read_bytes() for p in files], generated)

    def test_tree_paths(self):
        src = self.root / "src"
        child = src / "nested"
        child.mkdir(parents=True)
        (child / "original").write_bytes(b"keep")
        alias = self.root / "alias"
        alias.symlink_to(src, target_is_directory=True)
        dst = self.root / "dst"
        dst.mkdir()
        (dst / "old").write_bytes(b"old")
        tool = ANTT / "tools/call-twins/tree.py"
        for source, target in [
            (src, src),
            (src, child),
            (child, src),
            (src, alias),
            (alias, child),
            (child, alias / "nested" / "new"),
            (src, alias / "new"),
            (self.root / "absent", dst),
        ]:
            with self.subTest(source=source, target=target):
                result = run(self.root, sys.executable, "-B", tool, source, target)
                self.assertNotEqual(result.returncode, 0)
                self.assertNotIn("Traceback", result.stderr)
                self.assertEqual((child / "original").read_bytes(), b"keep")
                self.assertEqual((dst / "old").read_bytes(), b"old")
                self.assertTrue(alias.is_symlink())
                self.assertFalse((src / "new").exists())
                self.assertFalse((child / "new").exists())
        result = run(self.root, sys.executable, "-B", tool, src, dst)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((dst / "old").exists())
        self.assertEqual((dst / "nested/original").read_bytes(), b"keep")
        self.assertEqual((child / "original").read_bytes(), b"keep")

    def test_regen_paths(self):
        top = self.root / "antt"
        caller = self.root / "caller"
        caller.mkdir()
        cubical = self.root / "input/cubical.agda-lib"
        (cubical.parent / "Cubical").mkdir(parents=True)
        cubical.write_text("name: example\n", encoding="utf-8")
        port = top / "port/cubical"
        for folder in ("src/Cubical/Core", "src/Cubical/Foundations", "overrides"):
            (port / folder).mkdir(parents=True)
        for file in ("antt-project.json", "SPELLINGS.tsv", "ROOTS"):
            (port / file).touch()
        (port / "src/Cubical/Foundations/Prelude.antt").write_bytes(b"-- Notice\n")
        (port / "src/Cubical/Core/One.antt").write_bytes(b"-- Notice\n")
        (port / "src/Cubical/Core/Two.antt").write_bytes(b"-- Two\n")
        script = port / "regen.sh"
        shutil.copyfile(ANTT / "port/cubical/regen.sh", script)

        # Record every invocation without building or running the external tools.
        target = self.root / "build"
        for tool in [
            top / "tools/workspace/run",
            target / "release/agda2antt",
            target / "release/antt",
        ]:
            tool.parent.mkdir(parents=True, exist_ok=True)
            tool.write_text(
                "#!/bin/sh\n# Copyright 2026 TOS Network\n"
                'printf "%s\\n" "$@" > "$LOG/$1"\n',
                encoding="utf-8",
            )
            tool.chmod(0o755)

        for name in ("relative dir", "-work"):
            with self.subTest(name=name):
                work = caller / name
                logs = work / "logs"
                logs.mkdir(parents=True)
                other = top / name
                for folder in (work, other):
                    for sub in ("tree", "residue"):
                        (folder / sub).mkdir(parents=True)
                        (folder / sub / "old").write_bytes(b"keep")
                result = run(
                    caller,
                    "bash",
                    script,
                    name,
                    CUBICAL_AGDA_LIB=str(cubical),
                    CARGO_TARGET_DIR=str(target),
                    LOG=str(logs),
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                for sub in ("tree", "residue"):
                    self.assertFalse((work / sub / "old").exists())
                    self.assertEqual((other / sub / "old").read_bytes(), b"keep")
                self.assertEqual(
                    (work / "input/cubical.agda-lib").read_bytes(), cubical.read_bytes()
                )
                for step, option, path in [
                    ("port", "--work", work),
                    ("port", "--library", work / "input/cubical.agda-lib"),
                    ("port", "--out", work / "tree/src"),
                    ("residue", "--work", work),
                    ("residue", "--root", work / "tree"),
                    ("prune", "--root", work / "tree"),
                ]:
                    args = (logs / step).read_text("utf-8").splitlines()
                    self.assertEqual(args[args.index(option) + 1], str(path))
                two = work / "tree/src/Cubical/Core/Two.antt"
                self.assertIn(str(two), (logs / "fmt").read_text("utf-8").splitlines())
                self.assertTrue(two.read_bytes().startswith(b"-- Notice\n"))

        # A command substitution would strip the newline and clean the sibling.
        plain = caller / "sibling"
        unusual = caller / "sibling\n"
        alias = caller / "alias"
        alias.symlink_to(unusual, target_is_directory=True)
        for folder in (plain, unusual):
            for sub in ("tree", "residue"):
                (folder / sub).mkdir(parents=True)
                (folder / sub / "old").write_bytes(b"keep")
        logs = caller / "logs"
        logs.mkdir()
        for arg in (str(unusual), unusual.name, alias.name):
            with self.subTest(arg=arg):
                result = run(
                    caller,
                    "bash",
                    script,
                    arg,
                    CUBICAL_AGDA_LIB=str(cubical),
                    CARGO_TARGET_DIR=str(target),
                    LOG=str(logs),
                )
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertIn("newline", result.stderr)
                self.assertFalse(list(logs.iterdir()))
                for folder in (plain, unusual):
                    for sub in ("tree", "residue"):
                        self.assertEqual((folder / sub / "old").read_bytes(), b"keep")

    def test_second_reading_checks_both_exit_codes(self):
        checker = self.root / "fake checker"
        checker.write_text(
            """#!/bin/bash
set -eu
if [[ $ANTT_FLIP == none-such ]]; then
    echo 'no flip is called none-such'
    exit 2
fi
mkdir -p "$ANTT_CACHE_DIR"
touch "$ANTT_CACHE_DIR"/{one,two}.oantt
if [[ $ANTT_FLIP == fresh ]]; then
    exit "$FRESH"
fi
exit "$KEPT"
"""
        )
        checker.chmod(0o755)
        work = self.root / "work"
        source = self.root / "source"
        source.mkdir()
        for kept, fresh in [(0, 0), (7, 0), (0, 7), (7, 7)]:
            with self.subTest(kept=kept, fresh=fresh):
                result = run(
                    self.root,
                    "bash",
                    ANTT / "tools/second-reading/fresh.sh",
                    checker,
                    work,
                    source,
                    KEPT=str(kept),
                    FRESH=str(fresh),
                )
                self.assertEqual(
                    result.returncode, int(bool(kept or fresh)), result.stderr
                )
                self.assertIn("2 files, 0 differ", result.stdout)
                for mode, code in [("kept", kept), ("fresh", fresh)]:
                    self.assertEqual(
                        f"the {mode} check failed" in result.stdout, bool(code)
                    )
