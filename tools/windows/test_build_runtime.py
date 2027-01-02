# Copyright 2026 TOS Network
import os
import struct
import subprocess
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
    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_exact_paths(self):
        self.run_mock("test_exact_paths")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_reserved_names(self):
        self.run_mock("test_reserved_names")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_filename_units(self):
        self.run_mock("test_filename_units")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_path_errors(self):
        self.run_mock("test_path_errors")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_standard_device(self):
        self.run_mock("test_standard_device")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_current_exe(self):
        self.run_mock("test_current_exe")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_temp_dir(self):
        self.run_mock("test_temp_dir")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_open_trunc(self):
        self.run_mock("test_open_trunc")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_rename(self):
        self.run_mock("test_rename")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_removal(self):
        self.run_mock("test_removal")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_pipe_poll(self):
        self.run_mock("test_pipe_poll")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_pipe_mode(self):
        self.run_mock("test_pipe_mode")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_udp(self):
        self.run_mock("test_udp")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_events(self):
        self.run_mock("test_events")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_pair_failures(self):
        self.run_mock("test_stream_pair")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_multicast_adapter(self):
        self.run_mock("test_adapter")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_file_access(self):
        self.run_mock("test_file_access")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_append(self):
        self.run_mock("test_append")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_duplicate(self):
        self.run_mock("test_duplicate")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_file_times(self):
        self.run_mock("test_file_times")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_file_flush(self):
        self.run_mock("test_file_flush")

    @unittest.skipUnless(
        os.environ.get("STREAM_PAIR_CC"), "set STREAM_PAIR_CC to clang"
    )
    def test_dir_entry(self):
        self.run_mock("test_dir_entry")

    def run_mock(self, name):
        here = Path(__file__).resolve().parent
        source = here / "port/rattle/compiler/backend/object/src/windows.rt"
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            offsets(source.read_text(encoding="utf-8"), root)
            exe = root / f"{name}.exe"
            subprocess.run(
                [
                    os.environ["STREAM_PAIR_CC"],
                    "-masm=intel",
                    "-O2",
                    "-Wall",
                    "-Werror",
                    "-fno-builtin",
                    "-I",
                    root,
                    here / f"runtime/{name}.c",
                    "-o",
                    exe,
                ],
                check=True,
                timeout=120,
            )
            subprocess.run([exe], check=True, timeout=30)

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
