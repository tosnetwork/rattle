# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Exercise the pinned model loader and mutate WinCall premises."""

import os
import subprocess
import unittest
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import check_mapping
import win_call


class WinCallTests(unittest.TestCase):
    def test_fixture_required(self):
        with self.assertRaisesRegex(ValueError, "requires return fixtures"):
            check_mapping.check(None, [], win_call=Path("."))

    def test_model_digest(self):
        with (
            TemporaryDirectory() as temp,
            self.assertRaisesRegex(ValueError, "Foundation inputs"),
        ):
            win_call.mount(Path(temp) / "missing", Path(temp))

    def test_text_links(self):
        with TemporaryDirectory(dir=Path.cwd()) as temp:
            root = Path(temp).relative_to(Path.cwd())
            source = root / "x86/antt"
            source.mkdir(parents=True)
            for name in ("xed", "lean4"):
                target = root / "third_party" / name / "file.antt"
                target.parent.mkdir(parents=True)
                target.write_bytes(b"sample\r\n")
                (source / (name + ".antt")).write_bytes(
                    f"../../third_party/{name}/file.antt".encode()
                )
            win_call.materialize(source, root / "out")
            for name in ("xed", "lean4"):
                self.assertEqual(
                    (root / "out" / (name + ".antt")).read_bytes(), b"sample\n"
                )
            (source / "other.antt").write_bytes(b"../../other")
            with self.assertRaises(ValueError):
                win_call.materialize(source, root / "out")

    def reject(self, old, new):
        mount = win_call.mount

        def altered(foundation, root):
            imports = mount(foundation, root)
            file = root / "src/ExitBridge.antt"
            source = file.read_text(encoding="utf-8")
            self.assertEqual(source.count(old), 1)
            file.write_text(source.replace(old, new), encoding="utf-8", newline="\n")
            return imports

        self.reject_model(
            patch("win_call.mount", altered), b"ExitBridge.antt:", b"`bind`"
        )

    def reject_model(self, mutation, module, claim):
        if not os.environ.get("WINCALL_FOUNDATION"):
            self.skipTest("requires WinCall and the linked Dev fixture")
        capture = partial(subprocess.run, capture_output=True, timeout=300)
        with (
            mutation,
            patch("check_mapping.subprocess.run", capture),
            self.assertRaises(subprocess.CalledProcessError) as error,
        ):
            check_mapping.check(
                Path(os.environ["RETURN_ANTT"]).resolve(),
                [Path(os.environ["RETURN_IMAGE"])],
                heap=Path(os.environ["RETURN_BLOBS"]),
                return_sample=True,
                win_call=Path(os.environ["WINCALL_FOUNDATION"]),
            )
        output = error.exception.stdout + error.exception.stderr
        self.assertIn(module, output)
        self.assertIn(b"TypeMismatch", output)
        self.assertIn(claim, output)

    def test_wrong_slot(self):
        self.reject("table + 8 * 54", "table + 8 * 53")

    def test_wrong_code(self):
        self.reject("rdx % 4294967296 ≡ code", "rdx % 4294967296 ≡ code + 1")

    def test_wrong_return(self):
        self.reject("returnAddress P t x ≡ back", "returnAddress P t x ≡ back + 1")

    def test_writable_code(self):
        from win_load import projection

        def changed(data, index, slots):
            model = projection(data, index, slots)
            self.assertIn("flags = 1610612768", model)
            return model.replace("flags = 1610612768", "flags = 3758096416")

        self.reject_model(
            patch("win_load.projection", changed), b"Lib.antt:", b"`loadProfile0`"
        )

    def test_redirected_target(self):
        from win_load import application

        def changed(*args):
            model = application(*args)
            self.assertEqual(model.count("p.target loadedExit0"), 1)
            return model.replace("p.target loadedExit0", "p.target loadedExit0 + 1")

        self.reject_model(
            patch("win_load.application", changed), b"Lib.antt:", b"`loadedRequest0`"
        )
