# Copyright 2026 TOS Network
"""Exercise corpus evidence handling without running a compiler."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from compare_corpus import compare, read_report
from corpus import TARGETS, copy_case, inputs_hash, source_error

ROW = {
    "target": "x86_64-linux",
    "level": "baseline",
    "name": "sample",
    "source": "sample.rt",
    "status": "ran",
    "exit": 0,
    "stdout": "a" * 64,
    "bytes": 5,
    "inputs": "b" * 64,
    "library": "c" * 64,
}


class CorpusTests(unittest.TestCase):
    def test_reports(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "log"
            expected = {("sample.rt", "baseline"): "sample"}
            line = "timestamp RATTLE_CORPUS " + json.dumps(ROW) + "\n"
            path.write_text(line, encoding="utf-8")
            self.assertEqual(len(read_report(path, ROW["target"], expected)), 1)
            for text in (
                "",
                line * 2,
                line.replace("linux", "windows"),
                line.replace("baseline", "O3"),
            ):
                path.write_text(text, encoding="utf-8")
                with self.assertRaises(ValueError):
                    read_report(path, ROW["target"], expected)

    def test_mixed_inputs(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "log"
            expected = {("sample.rt", level): "sample" for level in ("baseline", "O3")}
            for field in ("inputs", "library"):
                path.write_text(
                    json.dumps(ROW)
                    + "\n"
                    + json.dumps(ROW | {"level": "O3", field: "0" * 64}),
                    encoding="utf-8",
                )
                with self.assertRaises(ValueError):
                    read_report(path, ROW["target"], expected)

    def test_errors(self):
        self.assertFalse(source_error(b"error: can't start a thread"))
        self.assertTrue(source_error(b"error: missing name\n --> D:/file.rt:12:4"))
        self.assertTrue(
            source_error(
                b"error: `app::main` must be defined in the crate's root, with no parameters"
            )
        )

    def test_classification(self):
        self.assertEqual(compare(ROW, ROW), "same")
        for delta, label in [
            ({"exit": 1}, "different exit"),
            ({"stdout": "e" * 64}, "different stdout"),
            ({"inputs": "f" * 64}, "different inputs"),
            ({"library": "d" * 64}, "different inputs"),
            ({"status": "rejected"}, "Windows rejected"),
            ({"status": "timeout"}, "timeout"),
        ]:
            self.assertEqual(compare(ROW, ROW | delta), label)
        self.assertEqual(
            compare(ROW | {"exit": 132}, ROW | {"exit": 101}),
            "different termination convention",
        )
        refused = {"inputs": "b" * 64, "library": "c" * 64, "status": "rejected"}
        self.assertEqual(compare(refused, refused), "both rejected")

    def test_copy(self):
        with TemporaryDirectory() as td:
            root = Path(td)
            src = root / "original/main.rt"
            src.parent.mkdir()
            original = b"// keep\nfn main() {}\n"
            src.write_bytes(original)
            a = copy_case(src, root / "a/src")
            self.assertEqual(src.read_bytes(), original)
            self.assertEqual(a.read_bytes(), b"// keep\n" + TARGETS + b"fn main() {}\n")
            b = copy_case(a, root / "b/src")
            self.assertEqual(inputs_hash([a.parent]), inputs_hash([b.parent]))
            (b.parent / "module.rt").write_bytes(b"")
            self.assertNotEqual(inputs_hash([a.parent]), inputs_hash([b.parent]))
