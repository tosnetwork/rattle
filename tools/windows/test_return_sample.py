# Copyright 2026 TOS Network
"""Replay against a real Dev image. Never execute modified files."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory

from acceptance import check_linked_runtime
from build_runtime import read_routines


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
        command = [
            sys.executable,
            "-B",
            str(Path(__file__).with_name("check_mapping.py")),
            "--antt",
            antt,
            "--heap",
            blobs,
            "--return-sample",
        ]
        subprocess.run([*command, image], check=True, timeout=300)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "changed.bin"
            for name, offset, diagnostic in (
                ("result", text + 1, "TypeMismatch: in `returnBody0`"),
                ("main", call + 1, "TacticRefused: in `returnCalls0`"),
                ("dispatch", call + 19, "TacticRefused: in `returnCalls0`"),
                ("selector", call + 9, "ValueError: unexpected main or exit call"),
                (
                    "handler",
                    dispatch + 1594,
                    "ValueError: expected one linked dispatch routine",
                ),
            ):
                with self.subTest(name=name):
                    changed = bytearray(data)
                    changed[offset] ^= 1
                    path.write_bytes(changed)
                    result = subprocess.run(
                        [*command, path], check=False, capture_output=True, timeout=300
                    )
                    log = result.stdout + result.stderr
                    self.assertEqual(result.returncode, 1, log)
                    self.assertIn(diagnostic.encode(), log)
                    if not diagnostic.startswith("ValueError"):
                        self.assertIn(b"1 rejected, 0 with holes", log)
