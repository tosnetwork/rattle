# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Run with python3 -B -m unittest discover -s tools/front-page from antt."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import counts


class TestCounts(unittest.TestCase):
    source = """
#[cfg(test)]
mod helpers;
#[cfg(test_foo)]
fn ordinary() {}
#[cfg(all(test_foo, unix))]
fn also_ordinary() {}
#[cfg(all(test, unix))]
fn unit() {}
#[cfg(any(test, antt_second_reading))]
fn first() {}
#[cfg(any(antt_second_reading, test))]
fn second() {}
#[cfg(test)]
use crate::{a, b::{c, d}};
pub use crate::{x, y};
"""

    def test_conditional_items(self):
        kept, modules = counts.without_tests(counts.mask(self.source))
        self.assertEqual(modules, ["helpers"])
        self.assertEqual(
            [line.strip() for line in kept.splitlines() if line.strip()],
            [
                "#[cfg(test_foo)]",
                "fn ordinary() {}",
                "#[cfg(all(test_foo, unix))]",
                "fn also_ordinary() {}",
                "pub use crate::{x, y};",
            ],
        )

    def test_crate_total(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / "src"
            src.mkdir()
            (src / "lib.rs").write_text(self.source)
            (src / "helpers.rs").write_text("fn test_helper() {}\n")
            with patch.object(counts, "crates", return_value={"sample": root}):
                # Two ordinary attributes, two functions, one public import.
                self.assertEqual(counts.code_lines("sample"), {"lib.rs": 5})
