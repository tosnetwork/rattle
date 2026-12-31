# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
import unittest
from pathlib import Path

from evidence import check

NAME = "stack::joins_threads"
LIST = (
    "1fddd4d9b4015f10 stack::joins_threads\n"
    "41b8ea4c1c6d80c2 stack::tests::starts_empty panics 6162\n"
    "d3e58a2ad2a53fa2 stack::skipped ignored"
)
REPORT = """ok      stack::joins_threads
ok      stack::tests::starts_empty
ignored stack::skipped
2 passed, 0 failed
"""


class Evidence(unittest.TestCase):
    def test_stack_runner(self):
        # Compiler output for tests/runner/stack, including nested modules.
        manifest = """1fddd4d9b4015f10 stack::joins_threads
41b8ea4c1c6d80c2 stack::tests::starts_empty
d3e58a2ad2a53fa2 stack::tests::reads_private_fields
d758592a65e4ea06 stack::tests::nested::calls_both_impls_through_dyn
"""
        path = Path(__file__).resolve().parents[2] / "tests/runner/stack/report.txt"
        report = path.read_bytes().decode()
        check(manifest, report, NAME, "2026-12-31")
        with self.assertRaisesRegex(ValueError, "test_name"):
            check(manifest, report, "stack::twice", "2026-12-31")

    def test_complete_names(self):
        for name in (NAME, "stack::tests::starts_empty"):
            check(LIST, REPORT, name, "2024-02-29")
        for name in (
            "",
            "joins_threads",
            "stack::joins",
            "stack::joins_threads_helper",
            "stack::twice",
            "stack::probe",
            "stack::starts_empty",
            "stack::skipped",
        ):
            with (
                self.subTest(name=name),
                self.assertRaisesRegex(ValueError, "test_name"),
            ):
                check(LIST, REPORT, name, "2024-02-29")

    def test_calendar(self):
        for day in ("2000-02-29", "2024-02-29", "2026-12-31"):
            check(LIST, REPORT, NAME, day)
        for day in (
            "1900-02-29",
            "2026-02-29",
            "2026-02-31",
            "2026-04-31",
            "2026-13-01",
            "0000-01-01",
            "2026-2-01",
            "20261220",
            "2026-W01-1",
            "2026-01-01\n",
            "",
        ):
            with (
                self.subTest(day=day),
                self.assertRaisesRegex(ValueError, "achieved_at"),
            ):
                check(LIST, REPORT, NAME, day)

    def test_unreliable_evidence(self):
        for manifest, report in (
            (LIST, REPORT.replace("ok      ", "FAILED  ")),
            (LIST, REPORT.replace("2 passed", "1 passed")),
            (LIST, REPORT.replace("joins_threads", "joins_threads_helper")),
            (LIST, REPORT.replace("ignored ", "ok      ")),
            (LIST, REPORT.split("2 passed")[0]),
            (LIST.replace("skipped", "joins_threads"), REPORT),
            (LIST.replace("41b8ea4c1c6d80c2", "1fddd4d9b4015f10"), REPORT),
            (LIST.replace("panics 6162", "panics x"), REPORT),
            (LIST.replace("\n", "\v"), REPORT),
            (LIST, REPORT.replace("\n", "\v")),
            ("", REPORT),
        ):
            with (
                self.subTest(manifest=manifest, report=report),
                self.assertRaises(ValueError),
            ):
                check(manifest, report, NAME, "2026-12-31")
