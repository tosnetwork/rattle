# Copyright 2026 TOS Network
import struct
import tempfile
import unittest
from pathlib import Path

from build_runtime import offsets, render, text_section


def image():
    data = bytearray(516)
    data[:2] = b"MZ"
    struct.pack_into("<I", data, 60, 64)
    struct.pack_into("<4sHH12xH", data, 64, b"PE\0\0", 0x8664, 1, 240)
    struct.pack_into("<H14xI", data, 88, 0x20B, 4096)
    struct.pack_into("<8s4I12xI", data, 328, b".text", 3, 4096, 4, 512, 0x60000020)
    data[512:] = b"abc\0"
    return data


class RuntimeTests(unittest.TestCase):
    def test_slot_after_null(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            offsets('    (0, "A"),\n    (1, "B"),\n', root)
            self.assertIn(".set IAT_B, 16", (root / "offsets.inc").read_text())
            self.assertIn("#define SLOT_B 2", (root / "iat.h").read_text())
            with self.assertRaises(ValueError):
                offsets('    (0, "A"),\n    (1, "A"),\n', root)

    def test_discard_padding(self):
        self.assertEqual(text_section(image(), linked=True), b"abc")

    def test_reject_link_changes(self):
        for position in (0, 64, 68, 70, 84, 88, 104, 328, 340, 348, 367):
            with self.subTest(position=position), self.assertRaises(ValueError):
                data = image()
                data[position] ^= 0x80
                text_section(data, linked=True)

    def test_reject_short_file(self):
        with self.assertRaises(ValueError):
            text_section(image()[:-1], linked=True)

    def test_reject_changed_bytes(self):
        for name in ("prestart", "system_call"):
            with self.assertRaises(ValueError):
                render(name, b"changed")
