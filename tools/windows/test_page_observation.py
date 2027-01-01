# Copyright 2026 TOS Network
"""Regression cases for the x64 Rattle page fixture."""

import unittest

from check_runtime import check_observations


class PageTests(unittest.TestCase):
    def test_observations(self):
        # Sequential releases permit address reuse between the four probes.
        valid = b"2097135 65536 2097152\n2097136 65536 2097152\n4194303 65536 4194304\n4194304 65536 4194304\n"
        check_observations(valid)
        for bad in (
            valid.split(b"\n", 1)[1],
            valid + valid,
            valid.replace(b"2097135", b"2097136"),
            valid.replace(b"65536", b"0"),
            valid.replace(b"65536", b"69632"),
            valid.replace(b"65536", b"18446744073709486080"),
            valid.replace(b"2097152", b"2097151"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_observations(bad)
