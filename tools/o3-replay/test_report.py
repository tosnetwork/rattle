# Copyright 2026 TOS Network
"""Negative controls for the paired replay."""

import json
import tempfile
import unittest
from copy import deepcopy
from pathlib import Path

from build import BASE, CHANGES, digest, targets
from replay import shape, verify_build
from report import report, summarize


def pair(index, phase):
    return {
        "change": "emit",
        "kind": "emit",
        "key": "regular",
        "index": index,
        "phase": phase,
        "pair": {
            name: {
                "output": "d15a6d0a248b804cb9325ac47fd68fece7ac5a16ed5d212e4da7e8ac61683789",
                "ns": (100 if name == "base" else 50) if phase == "time" else None,
                "samples": 2 if phase == "rss" else 0,
                "rss_kib": (500 if name == "base" else 400) if phase == "rss" else None,
            }
            for name in (["emit", "base"] if index % 2 else ["base", "emit"])
        },
    }


class Measurements(unittest.TestCase):
    def setUp(self):
        self.rows = [pair(i, p) for p, n in [("time", 2), ("rss", 4)] for i in range(n)]

    def result(self, rows):
        return summarize(rows, 2, ("emit", "emit", "regular"))

    def test_wrong_output(self):
        self.rows[1]["pair"]["emit"]["output"] = "0" * 64
        with self.assertRaises(ValueError):
            self.result(self.rows)

    def test_missing_and_duplicate(self):
        for bad in (
            self.rows[:-1],
            self.rows[:-1] + self.rows[:1],
            self.rows + self.rows[:1],
        ):
            with self.assertRaises(ValueError):
                self.result(bad)

    def test_order(self):
        self.rows[1]["pair"] = dict(reversed(self.rows[1]["pair"].items()))
        with self.assertRaises(ValueError):
            self.result(self.rows)

    def test_no_sample_is_not_zero(self):
        rows = deepcopy(self.rows)
        rows[-1]["pair"]["base"].update(samples=0, rss_kib=None)
        rows[-1]["pair"]["emit"]["rss_kib"] = 999
        result = self.result(rows)
        self.assertEqual(result["memory_pairs"], 3)
        self.assertEqual(result["ratio"], 2)
        self.assertEqual(result["wins"], 2)
        self.assertEqual(result["after_kib"], 400)
        for r in rows[2:]:
            r["pair"]["base"].update(samples=0, rss_kib=None)
        with self.assertRaises(ValueError):
            self.result(rows)

    def test_wrong_sample(self):
        self.rows[2]["pair"]["base"].update(samples=0, rss_kib=12)
        with self.assertRaises(ValueError):
            self.result(self.rows)

    def test_layout_wrap_tie(self):
        self.assertEqual(shape([0, 32768]), "2 [2, 2, 0, 2, 32769, 32767]")
        with self.assertRaises(ValueError):
            shape([5, 5])

    def test_entire_missing_case(self):
        with self.assertRaisesRegex(ValueError, "missing cases"):
            report([json.dumps(row) for row in self.rows], 2)

    def test_replaced_executable(self):
        with tempfile.TemporaryDirectory() as work:
            folder = Path(work)
            hashes = {}
            for variant in ("base", *CHANGES):
                for name in targets(variant):
                    path = folder / f"{variant}-{name}"
                    path.write_text(path.name)
                    hashes[path.name] = digest(path)
            (folder / "build.json").write_text(
                json.dumps({"base": BASE, "changes": CHANGES, "binaries": hashes})
            )
            verify_build(folder)
            (folder / "loads-runs").write_text("different image")
            with self.assertRaisesRegex(ValueError, "loads-runs"):
                verify_build(folder)
