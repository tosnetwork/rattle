# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Exercise unwind metadata from a fresh, isolated x64 runtime link."""

import os
import subprocess
import unittest
from pathlib import Path
from struct import pack, unpack_from
from tempfile import TemporaryDirectory

from build_runtime import link_runtime, offsets
from unwind import check_table, frames, linked, place, prologue, source_table

HERE = Path(__file__).resolve().parent


def fixture(code, records):
    # Rebase both the code and the compact table away from their lld RVAs.
    base = 8192
    table = (base + len(code) + 4095) & ~4095
    data, size = place(records, len(code), base, table)
    image = bytearray(table)
    image[base : base + len(code)] = code
    image.extend(data)
    samples = []
    for i, record in enumerate(records):
        depth = 0
        saved = [0] * 16
        at = table + 12 * i
        start, end, info = unpack_from("<III", image, at)
        if (
            (start, end) != (base + record.start, base + record.end)
            or not table + size <= info
            or image[info : info + len(record.info)] != record.info
        ):
            raise ValueError("bad placement")
        for pc, reg, n in ((0, 0, 0), *record.steps):
            depth += n // 8
            if reg:
                saved[reg] = depth
            samples.append(
                f"{{{at},{start + pc},{depth},{{{','.join(map(str, saved))}}}}}"
            )
    lines = [",".join(map(str, image[i : i + 32])) for i in range(0, len(image), 32)]
    return (
        "static const unsigned char image[] = {\n"
        + ",\n".join(lines)
        + "\n};\nstatic const struct sample samples[] = {\n"
        + ",\n".join(samples)
        + "\n};\n"
    )


class UnwindTests(unittest.TestCase):
    def test_record_bounds(self):
        text = bytes.fromhex("4883ec28 90909090 01040100 04420000")
        row = pack("<III", 4096, 4104, 4104)
        code, records = frames(text, row)
        self.assertEqual(code, text[:8])
        self.assertEqual(records[0].steps, ((4, 0, 40),))
        for changed, rows in (
            (text, row[:-1]),
            (text, row * 2),
            (text[:-1], row),
            (text, pack("<III", 4096, 4104, 4105)),
            (text, pack("<III", 4096, 4104, 4120)),
            (text, pack("<III", 4096, 4108, 4104)),
            (text[:13] + b"\x32" + text[14:], row),
        ):
            with (
                self.subTest(rows=rows, changed=changed),
                self.assertRaises(ValueError),
            ):
                frames(changed, rows)
        for at in (8192, 8201, 2**32 - 16):
            with self.assertRaises(ValueError):
                place(records, len(code), 8192, at)

    def test_register_and_header(self):
        code = bytes.fromhex("415790")
        info = bytes.fromhex("01020100 02f00000")
        self.assertEqual(prologue(code, info), ((2, 15, 8),))
        for i in range(6):
            changed = bytearray(info)
            changed[i] ^= 16
            with self.subTest(index=i), self.assertRaises(ValueError):
                prologue(code, changed)

    @unittest.skipUnless(os.getenv("STREAM_PAIR_CC"), "requires pinned LLVM tools")
    def test_link(self):
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            offsets(
                (HERE / "port/rattle/compiler/backend/object/src/windows.rt").read_text(
                    encoding="utf8"
                ),
                work,
            )
            link_runtime(HERE / "runtime", work, unwind=True)
            pe = (work / "emu.exe").read_bytes()
            code, records = linked(pe)
            self.assertEqual((len(code), len(records)), (53212, 47))
            self.assertEqual(sum(len(row.steps) for row in records), 297)
            data, size = place(records, len(code), 8192, 65536)
            self.assertEqual((len(data), size), (1280, 564))
            self.assertIn("pub fn frame_rows()", source_table(code, records))
            image = bytes(8192) + code
            check_table(image, 8192, len(image), data[:size], data[size:], 65536 + size)
            for pos in (0, 4, 8, size - 1, size, len(data) - 1):
                broken = bytearray(data)
                broken[pos] ^= 1
                with self.subTest(position=pos), self.assertRaises(ValueError):
                    check_table(
                        image,
                        8192,
                        len(image),
                        broken[:size],
                        broken[size:],
                        65536 + size,
                    )
            with self.assertRaises(ValueError):
                check_table(
                    image, 8192, len(image) - 1, data[:size], data[size:], 65536 + size
                )
            opt = unpack_from("<I", pe, 60)[0] + 24
            raw = unpack_from("<I", pe, opt + 260)[0]
            table = unpack_from("<I", pe, opt + 300)[0]
            for offset in (
                opt + 136,
                opt + 140,
                raw + 16,
                raw + len(code) + 1,
                table + 4,
            ):
                changed = bytearray(pe)
                changed[offset] ^= 1
                with self.subTest(offset=offset), self.assertRaises(ValueError):
                    linked(changed)
            (work / "fixture.h").write_text(fixture(code, records), encoding="ascii")
            subprocess.run(
                [
                    "x86_64-w64-mingw32-clang",
                    "-Wall",
                    "-Werror",
                    "-O2",
                    "-I.",
                    HERE / "runtime/test_unwind.c",
                    "-o",
                    "unwind.exe",
                ],
                cwd=work,
                check=True,
            )
            if os.name == "nt":
                subprocess.run([work / "unwind.exe"], check=True, timeout=30)
