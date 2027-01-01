# Copyright 2026 TOS Network
"""Replay against a real Dev image. Never execute modified files."""

import os
import subprocess
import unittest
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory

from acceptance import check_linked_runtime
from build_runtime import read_routines
from check_mapping import check


@unittest.skipUnless(
    all(os.getenv(name) for name in ("RETURN_IMAGE", "RETURN_BLOBS", "RETURN_ANTT")),
    "requires Dev return image, generated runtime and AnTT",
)
class TestReturn(unittest.TestCase):
    def test_linked_result(self):
        image = Path(os.environ["RETURN_IMAGE"])
        blobs = Path(os.environ["RETURN_BLOBS"])
        antt = Path(os.environ["RETURN_ANTT"]).resolve()
        data = image.read_bytes()
        start, dispatch = check_linked_runtime(data, read_routines(blobs))
        opt = unpack_from("<I", data, 60)[0] + 24
        text = unpack_from("<I", data, opt + 292)[0]
        call = start - 7 + 1543
        check(antt, [image], heap=blobs, return_sample=True)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "changed.bin"
            for name, offset, error in (
                ("result", text + 1, subprocess.CalledProcessError),
                ("main", call + 1, subprocess.CalledProcessError),
                ("dispatch", call + 19, subprocess.CalledProcessError),
                ("selector", call + 9, ValueError),
                ("handler", dispatch + 1594, ValueError),
            ):
                with self.subTest(name=name):
                    changed = bytearray(data)
                    changed[offset] ^= 1
                    path.write_bytes(changed)
                    with self.assertRaises(error):
                        check(antt, [path], heap=blobs, return_sample=True)
