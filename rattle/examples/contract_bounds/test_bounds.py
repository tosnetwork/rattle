# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

import unittest
from pathlib import Path

from bounds import review


class BoundsTest(unittest.TestCase):
    def setUp(self):
        self.source = Path(__file__).with_name("src").joinpath("main.rt").read_text()
        self.empty = self.source.replace("x < 101", "x < 100")

    def test_one_input(self):
        self.assertEqual(review(self.source), (0, "answer: admissible input: x = 100"))

    def test_two_origins(self):
        status, message = review(self.empty)
        self.assertEqual(status, 1)
        self.assertIn("line 10 (requires lower", message)
        self.assertIn("line 11 (requires upper", message)

    def test_different_parameters(self):
        pair = self.empty.replace("x: u32", "x: u32, y: u32").replace("x <", "y <")
        self.assertEqual(review(pair), (0, "answer: admissible input: x = 100, y = 0"))

    def test_open_and_closed(self):
        point = self.empty.replace("x < 100", "x ≤ 100")
        self.assertEqual(review(point)[0], 0)
        self.assertEqual(review(point.replace("100 ≤ x", "100 < x"))[0], 1)

    def test_type_limits(self):
        below = self.source.replace("100 ≤ x", "x < 0")
        above = self.source.replace("x < 101", "4294967295 < x")
        self.assertIn("u32 minimum", review(below)[1])
        self.assertIn("u32 maximum", review(above)[1])

    def test_unrecognized_is_inconclusive(self):
        for changed in ("x + 1 < 2", "other < 100", "x < x"):
            with self.subTest(changed=changed):
                self.assertEqual(review(self.source.replace("x < 101", changed))[0], 2)

    def test_no_partial_match(self):
        self.assertEqual(review(self.empty + self.source)[0], 2)
        comment = "// requires extra { x < 100 }\n"
        self.assertEqual(review(comment + self.source)[0], 0)


if __name__ == "__main__":
    unittest.main()
