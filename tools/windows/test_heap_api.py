# Copyright 2026 TOS Network
"""Check the ordered Rattle allocation transcript."""

import unittest

from heap_api import observations
from heap_cases import CASES


class HeapApiTests(unittest.TestCase):
    def test_observations(self):
        lines = [f"{size} {flags} 65536 1\n".encode() for _, size, flags in CASES]
        data = b"".join(lines)
        self.assertEqual(observations(data), [(65536, 1)] * len(CASES))
        for bad in [
            data + lines[0],
            b"".join(lines[:-1]),
            b"".join(reversed(lines)),
            data.replace(b"1060864", b"12288"),
            data.replace(b"65536", b"65535"),
            data.replace(b"65536", b"0"),
            data.replace(b"65536", str(2**64 - 65536).encode()),
            data.replace(b" 1\n", b" 0\n"),
            data.replace(b" 1\n", b" 4294967296\n"),
            data.replace(b" 1\n", b" +1\n"),
        ]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                observations(bad)
