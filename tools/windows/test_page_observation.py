# Copyright 2026 TOS Network
"""Regression cases for the x64 Rattle page fixture."""

import os
import subprocess
import unittest
from pathlib import Path

from check_runtime import check_observations


def observations():
    return b"".join(
        f"{size} 65536 {length} 65536 65536 17179873280 131072 65536 8388608 65536\n".encode()
        for size, length in (
            (2097135, 2097152),
            (2097136, 2097152),
            (4194303, 4194304),
            (4194304, 4194304),
        )
    )


class PageTests(unittest.TestCase):
    def test_observations(self):
        # Sequential releases permit address reuse between the four probes.
        valid = observations()
        check_observations(valid)
        for bad in (
            valid.split(b"\n", 1)[1],
            valid + valid,
            valid.replace(b"8388608", b"2097152"),
            valid.replace(b"8388608", b"8388609"),
            valid.replace(b"17179873280", b"4096"),
            valid.replace(b"131072", b"0"),
            valid.replace(b" 65536\n", b" 8192\n"),
            valid.replace(b"2097135", b"2097136"),
            valid.replace(b"65536", b"0"),
            valid.replace(b"65536", b"69632"),
            valid.replace(b"65536", b"18446744073709486080"),
            valid.replace(b"2097152", b"2097151"),
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_observations(bad)

    @unittest.skipUnless(os.environ.get("MAPPING_ANTT"), "requires AnTT")
    def test_query_model(self):
        from page_query import verify

        checker = Path(os.environ["MAPPING_ANTT"]).resolve(strict=True)
        samples = check_observations(observations())
        verify(checker, samples * 3)
        for index, value, diagnostic in (
            (4, 0, rb"TypeMismatch:.*in `before0`"),
            (5, 4096, rb"TypeMismatch:.*in `before0`"),
            (8, 4096, rb"TacticRefused:.*in `snapshot0`"),
            (9, 8192, rb"TypeMismatch:.*in `after0`"),
        ):
            with self.subTest(index=index):
                changed = list(samples[0])
                changed[index] = value
                with self.assertRaises(subprocess.CalledProcessError) as error:
                    verify(checker, [changed], capture=True)
                self.assertEqual(error.exception.returncode, 1)
                self.assertRegex(error.exception.stdout, diagnostic)
