# Copyright 2026 TOS Network
"""Synthetic log controls. These tests do not execute the Darwin suite."""

import json
import tempfile
import unittest
from pathlib import Path

from darwin_results import EXPECTED, REV, check_suite, review


def cargo_log(tests):
    rows = "".join(f"test module::{name} ... ok\n" for name in sorted(tests))
    return (
        rows
        + f"test result: ok. {len(tests)} passed; 0 failed; 0 ignored; 0 measured; 3 filtered out; finished in 0.10s\n"
    )


class Coverage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)
        self.host = f"Darwin synthetic\n{REV}\ncase-insensitive\ndevice-absent\nsignal40-absent\n"
        self.write("host", self.host)
        self.sample = {
            "os": "macos",
            "before": 1 << 20,
            "limit": 33 << 20,
            "touched": 65 << 20,
            "over": 34 << 20,
        }
        (self.out / "meter-probe.json").write_text(json.dumps(self.sample))
        (self.out / "meter-recovery.json").write_text(json.dumps(self.sample))
        (self.out / "meter-probe.err").write_bytes(b"")
        self.warning = (
            b"warning: cannot read resident memory. The --process-memory limit "
            b"cannot be enforced until a reading succeeds.\n"
        )
        (self.out / "meter-recovery.err").write_bytes(self.warning)
        for group, names in EXPECTED.items():
            log = cargo_log(names)
            if group in ("meter", "memory"):
                log = (
                    "Finished `release` profile [optimized] target(s) in 0.01s\n" + log
                )
            if group in ("core", "streams", "trust"):
                log += "no /dev/full on this host: synthetic\n"
            self.write(group, log)
        self.write(
            "floor",
            "floor.py: the case killed-namelessly is left out: this system has no signal 40\nfloor.py: its own cases pass\n",
        )

    def write(self, group, text):
        (self.out / f"{group}.log").write_text(text)

    def test_distinguishes_facilities(self):
        report = review(self.out)
        self.assertEqual(report["signal_40"], "omitted")
        self.assertEqual(report["dev_full"], "unavailable")
        self.assertEqual(report["non_utf8"], "directory entry tested")
        self.write(
            "modules",
            cargo_log(EXPECTED["modules"])
            + "filesystem refused non-UTF-8 filename: synthetic\n",
        )
        self.assertEqual(review(self.out)["non_utf8"], "creation refused (EILSEQ)")

    def test_trust_device_case_alone_is_incomplete(self):
        with self.assertRaisesRegex(ValueError, "trust missing"):
            check_suite(
                "trust", cargo_log({"nf_and_type_say_what_their_answer_rests_on"})
            )

    def test_incomplete_meter(self):
        for missing in (
            "a_number_is_found_after_a_long_line_and_across_the_read_buffer",
            "short_reads_keep_the_first_matching_line_and_all_its_digits",
            "missing_samples_warn_once_and_a_later_excess_still_stops_the_work",
            "missing_samples_let_the_worker_finish_but_zero_is_a_reading",
            "no_limit_needs_no_reading",
        ):
            with (
                self.subTest(missing=missing),
                self.assertRaisesRegex(ValueError, missing),
            ):
                self.write(
                    "meter",
                    "Finished `release` profile [optimized] target(s) in 0.01s\n"
                    + cargo_log(EXPECTED["meter"] - {missing}),
                )
                review(self.out)

    def test_warning_requires_recovery(self):
        for message in (b"", self.warning * 2, b"unrelated warning\n"):
            (self.out / "meter-recovery.err").write_bytes(message)
            with self.assertRaisesRegex(ValueError, "warning"):
                review(self.out)
        (self.out / "meter-recovery.err").write_bytes(self.warning)
        (self.out / "meter-probe.err").write_bytes(self.warning)
        with self.assertRaisesRegex(ValueError, "warning"):
            review(self.out)
        (self.out / "meter-probe.err").write_bytes(b"")
        (self.out / "meter-recovery.json").write_text(
            json.dumps(self.sample | {"over": 1})
        )
        with self.assertRaisesRegex(ValueError, "crossing"):
            review(self.out)

    def test_bad_meter_sample(self):
        for change in [
            {"os": "linux"},
            {"over": 33 << 20},
            {"over": None},
            {"before": True},
            {"touched": 32 << 20},
            {"limit": 1},
        ]:
            with (
                self.subTest(change=change),
                self.assertRaisesRegex(ValueError, "meter probe|RSS sample"),
            ):
                (self.out / "meter-probe.json").write_text(
                    json.dumps(self.sample | change)
                )
                review(self.out)

    def test_debug_meter(self):
        for group in ("meter", "memory"):
            with (
                self.subTest(group=group),
                self.assertRaisesRegex(ValueError, "optimized"),
            ):
                check_suite(group, cargo_log(EXPECTED[group]))

    def test_missing_cli_memory_suite(self):
        (self.out / "memory.log").unlink()
        with self.assertRaises(FileNotFoundError):
            review(self.out)

    def test_meter_cannot_replace_cli_memory_suite(self):
        self.write("memory", (self.out / "meter.log").read_text())
        with self.assertRaisesRegex(ValueError, "memory missing"):
            review(self.out)

    def test_other_host(self):
        self.write("host", self.host.replace("Darwin", "Linux"))
        with self.assertRaises(ValueError):
            review(self.out)

    def test_signal_omission_must_be_reported(self):
        self.write("floor", "floor.py: its own cases pass\n")
        with self.assertRaises(ValueError):
            review(self.out)

    def test_missing_device_must_be_reported_by_each_suite(self):
        self.write("trust", cargo_log(EXPECTED["trust"]))
        with self.assertRaises(ValueError):
            review(self.out)

    def test_missing_or_replaced_test(self):
        for k, names in EXPECTED.items():
            for name in names:
                with self.subTest(group=k, name=name), self.assertRaises(ValueError):
                    check_suite(
                        k,
                        (self.out / f"{k}.log")
                        .read_text()
                        .replace(f"::{name} ...", "::unexpected ..."),
                    )

    def test_duplicate_and_ignored(self):
        log = cargo_log(EXPECTED["identity"])
        for invalid in (
            log + log,
            log.replace("0 ignored", "1 ignored"),
            log.replace("... ok", "... ignored"),
        ):
            with self.assertRaises(ValueError):
                check_suite("identity", invalid)
