# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import report


class ReviewTest(unittest.TestCase):
    def run_with_events(self, directory, event):
        def build(args, **kwargs):
            flag = next(a for a in args if a.startswith("--build_event_json_file="))
            path = Path(flag.split("=", 1)[1])
            path.write_text(json.dumps(event(args[-1])) + "\n")

        with patch("report.subprocess.run", side_effect=build):
            return report.run(Path(directory) / "results")

    def test_two_versions_and_skip(self):
        def success(target):
            return {
                "id": {"targetCompleted": {"label": target}},
                "completed": {
                    "success": True,
                    "outputGroup": [{"name": "default", "fileSets": [{"id": "0"}]}],
                },
            }

        with tempfile.TemporaryDirectory() as tmp:
            result = self.run_with_events(tmp, success)
        delta = result["revision_changes"]
        self.assertEqual(set(delta["larger"]), {"body", "ensures"})
        self.assertEqual(len(delta["larger"]["ensures"]["after"]), 2)
        self.assertEqual(delta["increment"]["requires"]["before"], ["{ x < 255 }"])
        self.assertEqual(delta["increment"]["requires"]["after"], ["{ x < 254 }"])
        self.assertEqual(
            result["after"]["source_sha256"], result["skipped"]["source_sha256"]
        )
        for name in ("larger", "increment"):
            row = result["verification_changes"][name]
            self.assertEqual(
                row["proof"], {"before": "program verdict", "after": "skipped"}
            )
            self.assertIsNone(row["allowed_axioms"]["after"])

    def test_success_for_another_label_does_not_count(self):
        def wrong(target):
            return {
                "id": {"targetCompleted": {"label": target + ".tests"}},
                "completed": {
                    "success": True,
                    "outputGroup": [{"name": "default", "fileSets": [{"id": "0"}]}],
                },
            }

        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            self.run_with_events(tmp, wrong)

    def test_no_default_output(self):
        def no_binary(target):
            return {
                "id": {"targetCompleted": {"label": target}},
                "completed": {"success": True, "outputGroup": [{"name": "default"}]},
            }

        with tempfile.TemporaryDirectory() as tmp, self.assertRaises(ValueError):
            self.run_with_events(tmp, no_binary)

    def test_failed_build_does_not_yield_a_report(self):
        failure = subprocess.CalledProcessError(1, "bazel")
        with (
            tempfile.TemporaryDirectory() as tmp,
            patch("report.subprocess.run", side_effect=failure),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            report.run(Path(tmp) / "results")

    def test_unreviewed_body(self):
        text = (report.HERE / "after.rt").read_text()
        with self.assertRaises(ValueError):
            report.contracts(text.replace("    255", "    other()"))


if __name__ == "__main__":
    unittest.main()
