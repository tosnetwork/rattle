# Copyright 2026 TOS Network
"""Regression cases for the experimental console layout only."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory

from pe import check_image


def fixture():
    # Only the layout is populated. This fixture cannot run.
    data = bytearray(0x5000)
    data[:2] = b"MZ"
    pack_into("<I", data, 60, 64)
    pack_into("<4sHHIIIHH", data, 64, b"PE\0\0", 0x8664, 4, 0, 0, 0, 240, 0x22)
    opt = 88
    pack_into("<H", data, opt, 0x20B)
    pack_into("<IIQII", data, opt + 16, 0x2000, 0x2000, 0x140000000, 4096, 4096)
    pack_into("<II", data, opt + 56, 0x11000, 4096)
    pack_into("<H", data, opt + 68, 3)
    pack_into("<I", data, opt + 108, 16)
    pack_into("<II", data, opt + 120, 0x100C0, 40)
    pack_into("<II", data, opt + 208, 0x10010, 176)
    for index, (name, address, size, rights) in enumerate(
        [
            (b".rdata", 0x1000, 4096, 0x40000040),
            (b".text", 0x2000, 4096, 0x60000020),
            (b".data", 0x3000, 0xD000, 0xC0000040),
            (b".idata", 0x10000, 4096, 0xC0000040),
        ]
    ):
        pack_into(
            "<8sIIII12xI",
            data,
            opt + 240 + 40 * index,
            name,
            size,
            address,
            4096,
            4096 * (index + 1),
            rights,
        )
    # lea rcx,[rip+disp32] followed by lea r15,[rcx+16].
    pack_into(
        "<3si4s",
        data,
        0x2000,
        bytes.fromhex("488d0d"),
        0x10000 - 0x2007,
        bytes.fromhex("4c8d7910"),
    )
    data[0x200B:0x2039] = bytes.fromhex(
        "4883e4f04883ec4031c048890424488944240848894424104889442418"
        "4889e34881ec8000000041ff97a0000000"
    )
    # Twenty placeholder functions, TlsAlloc and a null slot.
    for offset in (0x4010, 0x40E8):
        pack_into("<21Q", data, offset, *([0x10198] * 20), 0x101A0)
    pack_into("<IIIII", data, 0x40C0, 0x100E8, 0, 0, 0x101B0, 0x10010)
    data[0x419A:0x419E] = b"Func"
    data[0x41A2:0x41AA] = b"TlsAlloc"
    data[0x41B0:0x41BC] = b"kernel32.dll"
    return data


def startup_fixture():
    data = fixture()
    for table in (0x4010, 0x40E8):
        pack_into("<Q", data, table, 0x101C0)
    data[0x41C2:0x41CD] = b"ExitProcess"
    entry = 0x2000
    data[entry + 57 : entry + 81] = bytes.fromhex(
        "89c083f8400f8364030000498947f86548891cc580140000"
    )
    data[entry + 936 : entry + 946] = bytes.fromhex("b90100000041ff170f0b")
    return data


def runtime_import_fixture(data):
    """Replace the one-DLL placeholders with both complete runtime tables."""
    from winuser import inventory

    slots = inventory()
    base = 0x10000
    page = bytearray(4096)
    size = max(slots) + 16
    descriptor = 16 + size
    extent = 20 * (1 + sum(offset - 8 not in slots for offset in slots))
    lookup = descriptor + extent
    cursor = lookup + size
    pack_into("<II", data, 88 + 120, base + descriptor, extent)
    pack_into("<II", data, 88 + 208, base + 16, size)
    names = {}
    for offset, (dll, symbol) in sorted(slots.items()):
        if offset - 8 not in slots:
            pack_into(
                "<5I",
                page,
                descriptor,
                base + lookup + offset,
                0,
                0,
                base + cursor,
                base + 16 + offset,
            )
            descriptor += 20
            label = dll.encode("ascii") + b"\0"
            page[cursor : cursor + len(label)] = label
            cursor += len(label)
        cursor += cursor % 2
        for table in (16, lookup):
            pack_into("<Q", page, table + offset, base + cursor)
        cursor += 2
        names[symbol] = 0x4000 + cursor
        label = symbol.encode("ascii") + b"\0"
        page[cursor : cursor + len(label)] = label
        cursor += len(label)
    if cursor > 4096:
        raise ValueError("fixture imports exceed one page")
    data[0x4000:0x5000] = page
    return names


def manifest_fixture(base=fixture):
    from pe import MANIFEST

    data = base()
    data.extend(bytes(4096))
    pack_into("<H", data, 70, 5)
    pack_into("<I", data, 144, 0x12000)
    pack_into("<II", data, 216, 0x11000, 88 + len(MANIFEST))
    pack_into(
        "<8sIIII12xI", data, 488, b".rsrc", 4096, 0x11000, 4096, 0x5000, 0x40000040
    )
    for i, (key, target) in enumerate(((24, 0x80000018), (1, 0x80000030), (0, 72))):
        pack_into("<HII", data, 0x500E + 24 * i, 1, key, target)
    pack_into("<II", data, 0x5048, 0x11058, len(MANIFEST))
    data[0x5058 : 0x5058 + len(MANIFEST)] = MANIFEST
    return data


class MappingTests(unittest.TestCase):
    def test_runtime_cell(self):
        for byte in range(16):
            with self.subTest(byte=byte):
                data = fixture()
                data[0x4000 + byte] = 1
                with self.assertRaisesRegex(ValueError, "runtime cell"):
                    check_image(data)

    def test_layout(self):
        data = fixture()
        check_image(data)
        for offset, reason in [
            (68, "x64 COFF header"),
            (107, "entry point"),
            (240, "unexpected directory 5"),
            (407, "section permissions"),
            (468, "noncontiguous sections"),
            (0x4010, "IAT copy"),
        ]:
            with self.subTest(offset=offset):
                broken = data.copy()
                broken[offset] ^= 128
                with self.assertRaisesRegex(ValueError, reason):
                    check_image(broken)

    def test_long_path_manifest(self):
        with self.assertRaisesRegex(ValueError, "missing manifest"):
            check_image(fixture(), require_manifest=True)
        data = manifest_fixture()
        check_image(data, require_manifest=True)
        for offset in (16, 20, 40, 64, 72, 76, 88, 4095):
            with self.subTest(offset=offset):
                broken = data.copy()
                broken[0x5000 + offset] ^= 1
                with self.assertRaisesRegex(ValueError, "manifest resource"):
                    check_image(broken)

    @unittest.skipUnless(os.environ.get("MAPPING_ANTT"), "set MAPPING_ANTT")
    def test_resource_binding_limit(self):
        from check_mapping import HERE, PROJECT, instance

        claim = instance(manifest_fixture(), 0)
        # Let binding overwrite one byte of .rsrc in both the theorem
        # statement and its application. The pre-binding claim still holds.
        limit = "replacement 69632 (69632 + i)"
        self.assertEqual(claim.count(limit), 2)
        with TemporaryDirectory(dir=HERE) as folder:
            root = Path(folder)
            project = "antt-project.json"
            (root / project).write_bytes((PROJECT / project).read_bytes())
            (root / "src").mkdir()
            model = (PROJECT / "src/Lib.antt").read_text(encoding="utf-8")
            for end in (69632, 69633):
                altered = claim.replace(limit, f"replacement {end} (69632 + i)")
                (root / "src/Lib.antt").write_text(
                    model + altered, encoding="utf-8", newline="\n"
                )
                result = subprocess.run(
                    [
                        os.environ["MAPPING_ANTT"],
                        "check",
                        "--no-cache",
                        "-j",
                        "4",
                        root / "src",
                    ],
                    check=False,
                    capture_output=True,
                )
                self.assertEqual(
                    result.returncode, int(end > 69632), result.stdout[:1000]
                )
                if end > 69632:
                    self.assertIn(b"boundResource0", result.stdout)

    def test_entry_prefix(self):
        from check_mapping import instance

        data = fixture()
        instance(data, 0)
        for i in (0, 1, 2, 6, 7, 8, 9, 10):
            with self.subTest(i=i):
                broken = data.copy()
                broken[0x2000 + i] ^= 128
                check_image(broken)
                with self.assertRaisesRegex(ValueError, "entry prefix"):
                    instance(broken, 0)

    @unittest.skipUnless(
        os.environ.get("MAPPING_ANTT"), "set MAPPING_ANTT to run the proof pair"
    )
    def test_base_overflow(self):
        with TemporaryDirectory() as folder:
            sample = Path(folder) / "image.exe"
            data = fixture()
            cmd = [
                sys.executable,
                "-B",
                Path(__file__).with_name("check_mapping.py"),
                "--antt",
                os.environ["MAPPING_ANTT"],
                sample,
            ]
            sample.write_bytes(data)
            subprocess.run(cmd, check=True)
            pack_into("<Q", data, 112, 2**64 - 65536)
            check_image(data)
            sample.write_bytes(data)
            refused = subprocess.run(cmd, check=False, capture_output=True)
            self.assertEqual(refused.returncode, 1)
            self.assertIn(b"TacticRefused", refused.stdout)
            self.assertIn(b"first0", refused.stdout)

            # A stale RIP-relative displacement still has the expected
            # opcodes and layout, but no longer reaches the runtime cell.
            data = fixture()
            data[0x2003] ^= 1
            check_image(data)
            sample.write_bytes(data)
            refused = subprocess.run(cmd, check=False, capture_output=True)
            self.assertEqual(refused.returncode, 1)
            self.assertIn(b"address0", refused.stdout)
            self.assertIn(b"TypeMismatch", refused.stdout)

    @unittest.skipUnless(os.environ.get("MAPPING_ANTT"), "set MAPPING_ANTT")
    def test_encoding_mismatch(self):
        from check_mapping import HERE, PROJECT, instance

        # Simulate an extractor that supplied a different LEA offset after
        # Python validated the prefix. The address equations are unchanged.
        data = fixture()
        claim = instance(data, 0)
        original = tuple(data[0x2000:0x200B])
        changed = (*original[:-1], 24)
        self.assertEqual(claim.count(str(original)), 1)
        with TemporaryDirectory(dir=HERE) as folder:
            root = Path(folder)
            manifest = "antt-project.json"
            (root / manifest).write_bytes((PROJECT / manifest).read_bytes())
            (root / "src").mkdir()
            model = (PROJECT / "src/Lib.antt").read_text(encoding="utf-8")
            (root / "src/Lib.antt").write_text(
                model + claim.replace(str(original), str(changed)),
                encoding="utf-8",
                newline="\n",
            )
            refused = subprocess.run(
                [
                    os.environ["MAPPING_ANTT"],
                    "check",
                    "--no-cache",
                    "-j",
                    "4",
                    root / "src",
                ],
                check=False,
                capture_output=True,
            )
            self.assertEqual(refused.returncode, 1)
            self.assertIn(b"encoding0", refused.stdout)
            self.assertIn(b"TypeMismatch", refused.stdout)

    @unittest.skipUnless(os.environ.get("MAPPING_ANTT"), "set MAPPING_ANTT")
    def test_startup_transitions(self):
        from check_mapping import HERE, PROJECT

        # The low DWORD is 63. The index cell starts at 9992 and the
        # final slot at 5752. A 0x1234 pointer starts with bytes 52, 18.
        rows = [
            ("tls_next 8192 868 4294967359", 8273),
            ("tls_next 8192 868 64", 9128),
            ("tls_next 8192 868 4294967295", 9128),
        ]
        for addr, value in ((15, 170), (16, 0), (23, 7), (24, 170)):
            rows.append((f"bind_iat 16 8 untouched index_byte {addr}", value))
        for raw, expected in (
            (4294967359, [170, 63, 0, 170, 52, 18, 0, 170]),
            (64, [170] * 8),
        ):
            for addr, value in zip(
                [9991, 9992, 9999, 10000, 5752, 5753, 5759, 5760], expected, strict=True
            ):
                rows.append(
                    (f"tls_mem little untouched 10000 0 {raw} 4660 {addr}", value)
                )
        rows.extend([("stack_next 8192 0", 9128), ("stack_next 8192 65536", 8447)])
        # The limit at 0x0400bc00 goes to the 8 bytes beginning at sp + 88.
        for ptr, values in (
            (0, [170] * 10),
            (65536, [170, 0, 188, 0, 4, 0, 0, 0, 0, 170]),
        ):
            for addr, value in enumerate(values, 1087):
                rows.append((f"stack_mem untouched 1000 {ptr} {addr}", value))
        # Each missing capability must divert execution to old_processor.
        minimal = [7, 0x38C01000, 6, 296, 32]
        for regs in (minimal, [8, *minimal[1:]], [0xFFFFFFFF] * 5):
            rows.append(("cpu_pc 8192 " + " ".join(map(str, regs)), 8380))
        for register, mask in enumerate(minimal):
            for bit in range(32):
                if mask & (1 << bit):
                    regs = minimal.copy()
                    regs[register] ^= 1 << bit
                    rows.append(("cpu_pc 8192 " + " ".join(map(str, regs)), 8851))
        for n in (0, 2097135, 2097136, 4194303, 4194304, 2**64 - 1):
            for flags in (33, 34, 35, 0x20022):
                top = flags == 34 and 2097136 <= n < 4194304
                rows.append((f"heap_request {flags} {n}", 0x103000 if top else 0x3000))
        for high in (0, 1, 2**32 - 1):
            for low in (8, 9, 10):
                rows.append(
                    (f"mmap_entry {high * 2**32 + low}", 564 if low == 9 else 188)
                )
        for ptr in (0, 1, 2**32, 2**64 - 4096, 2**64 - 1):
            rows.append((f"mmap_next {ptr}", 417 if ptr else 408))
            rows.append((f"mmap_result {ptr}", ptr if ptr else 2**64 - 12))
        rows.extend(
            [
                ("thread_exit_entry 4294967356", 1546),
                ("thread_exit_entry 231", 269),
                ("thread_exit_path 0 0", 1600),
                ("thread_exit_path 4294967296 4294967296", 1578),
                ("thread_exit_path 65536 4294967297", 1600),
                ("pending_words untouched 1024 65536 4096 1026", 1),
                ("pending_words untouched 1024 65536 4096 1033", 16),
                ("pending_words untouched 1024 65536 4096 1040", 170),
                ("region_query 123 123 48", 994),
                ("region_query 123 124 0", 994),
                ("region_query 123 124 48", 898),
                ("region_clip 8192 4096", 4096),
                ("region_clip 8192 8192", 8192),
                ("region_clip 8192 12288", 8192),
                ("region_action 4096", 934),
                ("region_action 8192", 989),
                ("region_action 65536", 989),
                ("region_after 4294967296", 989),
                ("region_after 4294967297", 957),
                ("advice_next (advice_step 1 0)", 408),
                ("advice_next (advice_step 1 4294967296)", 404),
                ("advice_next (advice_step 2 65536)", 408),
                ("release_stack 9 10 5", 666),
                ("release_stack 10 10 5", 646),
                ("release_stack 14 10 5", 646),
                ("release_stack 15 10 5", 666),
                ("release_end 65536 4096", 69632),
                ("release_end 65536 4097", 73728),
                ("release_owner 48 4096 65536", 65536),
                ("release_owner 48 65536 65536", 0),
                ("release_owner 0 4096 65536", 0),
                ("release_return 4294967296", 747),
                ("release_return 4294967297", 404),
            ]
        )
        for first in (0, 1):
            for last in (0, 1):
                for beyond in (0, 1):
                    rows.append(
                        (
                            f"release_path 1 {first} {last} {beyond}",
                            724 if first and last and not beyond else 747,
                        )
                    )
        claims = "\nabbrev untouched : ℕ → ℕ\nuntouched i = 170\n"
        claims += "abbrev index_byte : ℕ → ℕ\nindex_byte i = i\n"
        for index, (expr, value) in enumerate(rows):
            claims += f"vector{index} : {expr} ≡ {value}\n"
            if expr.startswith("bind_iat "):
                claims += "unfolding bind_iat\n"
            claims += f"vector{index} = refl\n"
        from check_mapping import heap_claims, instance

        data = manifest_fixture(startup_fixture)
        selector = bytes.fromhex(
            "31c94889f241b8003000004983fa227516488d861000e0ff483d10002000"
            "73074181c80000100041b90400000041ff5708"
        )
        names = runtime_import_fixture(data)
        dispatch = bytearray(1610)
        dispatch[175:188] = bytes.fromhex("4c8d791083f8090f8478010000")
        dispatch[408:417] = bytes.fromhex("48c7c0f4ffffffeb00")
        dispatch[564:613] = selector
        dispatch[613:627] = bytes.fromhex("4885c00f842affffffe92effffff")
        dispatch[188:197] = bytes.fromhex("83f80b0f84ae010000")
        dispatch[404:408] = bytes.fromhex("31c0eb09")
        dispatch[627:999] = bytes.fromhex(
            "488b4c24604839f9721d488d14374839d17314488d8424c00100004889384889"
            "7008e9fafeffff4989fc4c8d2c374c89e1e8580000004c39e0753d498d4dffe8"
            "4a0000004c39e0752f498d8dff0f00004881e100f0ffffe8320000004c39e074"
            "174c89e131d241b80080000041ff571085c00f85a9feffff488b7c2468488b74"
            "247031dbe85c000000e993feffff4883ec28488d94246001000041b830000000"
            "41ff57184885c0741631c081bc248001000000000100480f4584246801000048"
            "83c428c383fa040f8554feffffbb01000000e80e00000083fb020f8445feffff"
            "e93cfeffff4883ec284989fc4c8d2c374d39ec737a4c89e1488d942460010000"
            "41b83000000041ff57184885c074604c8bb424600100004c03b424780100004d"
            "39ee4d0f47f581bc24800100000010000075374c89e14c89f24c29e241b80040"
            "000041ff571085db74204c89e14c89f24c29e241b80010000041b90400000041"
            "ff57084885c07502b3024d89f4eb814883c428c3"
        )
        dispatch[1546:1610] = bytes.fromhex(
            "488d8424c0010000488b084885c9742631d241b80080000041ff571085c07516"
            "488d8424c0010000488b38488b700831dbe818fdffff8b4c246841ff57280f0b"
        )
        dispatch[1434:1475] = bytes.fromhex(
            "4883e4f04883ec4031c04889042448894424084889442410488b4170488b40f8"
            "65488924c580140000"
        )
        dispatch[233:242] = bytes.fromhex("83f81c0f8445020000")
        dispatch[260:269] = bytes.fromhex("83f83c0f84fd040000")
        dispatch[0:44] = bytes.fromhex(
            "4989e34889cc488b490865488b0ccd801400004887e14881ecc00100004c895c"
            "246048897c24684889742470"
        )
        data[0x2800 : 0x2800 + len(dispatch)] = dispatch
        routines = (bytes(data[0x2007:0x2051]), dispatch)
        claims += instance(data, 0) + heap_claims(data, routines, 0)
        from release_check import release_claims

        for symbol in ("VirtualAlloc", "VirtualFree", "VirtualQuery", "ExitThread"):
            changed = data.copy()
            changed[names[symbol]] ^= 1
            with self.assertRaisesRegex(ValueError, "runtime import order"):
                heap_claims(changed, routines, 0)
            with self.assertRaisesRegex(ValueError, "release slot"):
                release_claims(changed, 0x2800, 0)
        for i in (
            *range(44),
            *range(175, 197),
            *range(233, 242),
            *range(260, 269),
            *range(404, 417),
            *range(564, 999),
            *range(1434, 1475),
            *range(1546, 1610),
        ):
            changed = data.copy()
            changed[0x2800 + i] ^= 1
            with self.assertRaisesRegex(ValueError, "linked dispatch"):
                heap_claims(changed, routines, 0)
        with TemporaryDirectory(dir=HERE) as folder:
            root = Path(folder)
            manifest = "antt-project.json"
            (root / manifest).write_bytes((PROJECT / manifest).read_bytes())
            (root / "src").mkdir()
            model = (PROJECT / "src/Lib.antt").read_text(encoding="utf-8")
            cmd = [
                os.environ["MAPPING_ANTT"],
                "check",
                "--no-cache",
                "-j",
                "3",
                root / "src",
            ]
            for before, after, name in [
                ("", "", ""),
                (
                    "cond (ltb (normalized raw) 64)",
                    "cond (ltb (normalized raw) 65)",
                    "tls_",
                ),
                ("ltb i (start + width)", "ltb i (start + width + 1)", "vector"),
                ("39 - 32, 65", "38 - 32, 65", "heapBytes"),
                ("cpu_word mmap_forward", "cpu_word 375", "mmapGate"),
                ("cpu_word mmap_errno", "cpu_word 12", "mmapFailure"),
                ("cpu_word mmap_to_error", "cpu_word mmap_to_done", "mmapBranches"),
                ("1546 - 269", "1547 - 269", "releaseBytes_exit_gate"),
                ("1600 - 1578", "1599 - 1578", "releaseBytes_dispose"),
                ("856 - 1600", "857 - 1600", "releaseBytes_retry"),
                ("179, 2", "179, 1", "releaseBytes_recommit"),
                ("408 - 851", "404 - 851", "releaseBytes_advice"),
                ("cpu_word (16384)", "cpu_word (32768)", "releaseBytes_drop"),
                ("352 + 24", "352 + 16", "releaseBytes_clip"),
                ("256 + 867 - 994", "256 + 868 - 994", "releaseBytes_advance"),
                ("cpu_word (32768)", "cpu_word (16384)", "releaseBytes_free"),
                ("747 - 724", "746 - 724", "releaseBytes_end"),
                ("cpu_word (352 + 8)", "cpu_word (352 + 16)", "releaseBytes_owner"),
                ("cpu_word heap_top", "cpu_word heap_base", "heapBytes"),
                ("word / (256 ^ k)", "word / (256 ^ (7 - k))", "vector"),
            ]:
                with self.subTest(mutation=after):
                    self.assertIn(before, model)
                    (root / "src/Lib.antt").write_text(
                        model.replace(before, after) + claims,
                        encoding="utf-8",
                        newline="\n",
                    )
                    checked = subprocess.run(cmd, check=False, capture_output=True)
                    self.assertEqual(
                        checked.returncode, int(bool(name)), checked.stdout[:1000]
                    )
                    if name:
                        self.assertIn(name.encode(), checked.stdout)
                        self.assertIn(b"TypeMismatch", checked.stdout)

    @unittest.skipUnless(os.environ.get("MAPPING_ANTT"), "set MAPPING_ANTT")
    def test_tls_result(self):
        data = startup_fixture()
        entry = 0x2000
        with TemporaryDirectory() as folder:
            sample = Path(folder) / "startup.exe"
            cmd = [
                sys.executable,
                "-B",
                Path(__file__).with_name("check_mapping.py"),
                "--tls-result",
                "--antt",
                os.environ["MAPPING_ANTT"],
                sample,
            ]
            sample.write_bytes(data)
            subprocess.run(cmd, check=True)
            for offset, name in [
                (57, b"returnBytes0"),
                (64, b"failureBytes0"),
                (937, b"failureBytes0"),
                (None, b"exitSlot0"),
            ]:
                with self.subTest(offset=offset):
                    altered = data.copy()
                    if offset is None:
                        for table in (0x4010, 0x40E8):
                            pack_into("<QQ", altered, table, 0x10198, 0x101C0)
                    else:
                        altered[entry + offset] ^= 1
                    check_image(altered)
                    sample.write_bytes(altered)
                    refused = subprocess.run(cmd, check=False, capture_output=True)
                    self.assertEqual(refused.returncode, 1)
                    self.assertIn(name, refused.stdout)
                    self.assertIn(b"TypeMismatch", refused.stdout)

    @unittest.skipUnless(os.environ.get("MAPPING_ANTT"), "set MAPPING_ANTT")
    def test_cpu_start(self):
        data = startup_fixture()
        for table in (0x4010, 0x40E8):
            pack_into("<Q", data, table + 8, 0x101F0)
            pack_into("<Q", data, table + 80, 0x101D0)
            pack_into("<Q", data, table + 144, 0x101E0)
        data[0x41F2:0x41FE] = b"VirtualAlloc"
        data[0x41D2:0x41DE] = b"GetStdHandle"
        data[0x41E2:0x41EE] = b"SetErrorMode"
        entry = 0x2000
        data[entry + 81 : entry + 200] = bytes.fromhex(
            "4889dd31c00fa283f8070f8232020000"
            "b8010000000fa281e10010c03881f90010c0380f8519020000"
            "31c90f01d083e00683f8060f8508020000"
            "b80700000031c90fa281e32801000081fb280100000f85ed010000"
            "b8010000800fa2f7c1200000000f84da010000"
            "4889ebb90380000041ff9790000000"
        )
        data[entry + 200 : entry + 255] = bytes.fromhex(
            "31c9ba0000000441b80030000041b90400000041ff5708"
            "4885c00f84c00200004989c44c8da80000f003498d842400bcff034889442458"
        )
        data[entry + 659 : entry + 668] = bytes.fromhex("b9f4ffffff41ff5750")
        with TemporaryDirectory() as folder:
            sample = Path(folder) / "cpu.exe"
            cmd = [
                sys.executable,
                "-B",
                Path(__file__).with_name("check_mapping.py"),
                "--cpu-start",
                "--antt",
                os.environ["MAPPING_ANTT"],
                sample,
            ]
            sample.write_bytes(data)
            subprocess.run(cmd, check=True)
            for offset, name in [
                (57, "returnBytes"),
                (93, "cpuBytes_top"),
                (106, "cpuBytes_one"),
                (129, "cpuBytes_state"),
                (162, "cpuBytes_seven"),
                (180, "cpuBytes_ext"),
                (196, "cpuBytes_ready"),
                (206, "cpuBytes_allocate"),
                (210, "cpuBytes_allocate"),
                (215, "cpuBytes_allocate"),
                (222, "cpuBytes_allocate"),
                (227, "cpuBytes_allocated"),
                (228, "cpuBytes_allocated"),
                (240, "cpuBytes_limits"),
                (248, "cpuBytes_limits"),
                (254, "cpuBytes_limits"),
                (667, "cpuBytes_old"),
                (None, "cpuSlotSetErrorMode"),
                (None, "cpuSlotVirtualAlloc"),
            ]:
                with self.subTest(offset=offset, claim=name):
                    altered = data.copy()
                    if offset is None:
                        pos, symbol = (
                            (8, 0x101F0)
                            if name == "cpuSlotVirtualAlloc"
                            else (144, 0x101E0)
                        )
                        for table in (0x4010, 0x40E8):
                            pack_into("<QQ", altered, table + pos, 0x10198, symbol)
                    else:
                        altered[entry + offset] ^= 1
                    check_image(altered)
                    sample.write_bytes(altered)
                    result = subprocess.run(cmd, check=False, capture_output=True)
                    self.assertEqual(result.returncode, 1)
                    self.assertIn((name + "0").encode(), result.stdout)
                    self.assertIn(b"TypeMismatch", result.stdout)

    def test_tls_name(self):
        from check_mapping import instance

        data = fixture()
        data[0x41A2] = ord("X")
        check_image(data)
        with self.assertRaisesRegex(ValueError, "TlsAlloc"):
            instance(data, 0)

    @unittest.skipUnless(os.environ.get("MAPPING_ANTT"), "set MAPPING_ANTT")
    def test_tls_mutations(self):
        with TemporaryDirectory() as folder:
            sample = Path(folder) / "image.exe"
            for name in (b"setup0", b"call0", b"target0"):
                with self.subTest(declaration=name):
                    data = fixture()
                    if name == b"setup0":
                        data[0x200B + 7] ^= 16  # change the first stack reservation
                    elif name == b"call0":
                        data[0x2000 + 53] ^= 8  # call a different IAT slot
                    else:
                        # Swap the last two functions in both import tables.
                        for table in (0x4010, 0x40E8):
                            pack_into("<QQ", data, table + 19 * 8, 0x101A0, 0x10198)
                    check_image(data)
                    sample.write_bytes(data)
                    refused = subprocess.run(
                        [
                            sys.executable,
                            "-B",
                            Path(__file__).with_name("check_mapping.py"),
                            "--antt",
                            os.environ["MAPPING_ANTT"],
                            sample,
                        ],
                        check=False,
                        capture_output=True,
                    )
                    self.assertEqual(refused.returncode, 1)
                    self.assertIn(name, refused.stdout)
                    self.assertIn(b"TypeMismatch", refused.stdout)

    def test_ffi_import_table(self):
        from check_mapping import instance

        data = fixture()
        self.assertEqual(check_image(data)[0x100B0], ("kernel32.dll", "TlsAlloc"))
        with self.assertRaisesRegex(ValueError, "missing ABI calls"):
            instance(data, 0, ffi=True)

    @unittest.skipUnless(
        os.environ.get("MAPPING_ANTT") and os.environ.get("MAPPING_ABI_IMAGE"),
        "set MAPPING_ABI_IMAGE and MAPPING_ANTT for the MSVC fixture",
    )
    def test_ffi_frames(self):
        from check_mapping import instance
        from ffi_frame import CALL

        data = bytearray(Path(os.environ["MAPPING_ABI_IMAGE"]).read_bytes())
        instance(data, 0, ffi=True)
        match = next(m for m in CALL.finditer(data) if data[m.start() + 11] == 6)
        at = match.start()
        for offset, diagnostic in (
            (0, "missing ABI calls"),
            (3, "import thunk"),
            (16, "foreign call adapter"),
        ):
            with self.subTest(offset=offset):
                broken = data.copy()
                broken[at + offset] ^= 1
                with self.assertRaisesRegex(ValueError, diagnostic):
                    instance(broken, 0, ffi=True)

        with TemporaryDirectory() as folder:
            image = Path(folder) / "abi.exe"
            cmd = [
                sys.executable,
                "-B",
                Path(__file__).with_name("check_mapping.py"),
                "--antt",
                os.environ["MAPPING_ANTT"],
                "--ffi",
                image,
            ]
            image.write_bytes(data)
            subprocess.run(cmd, check=True)
            # Four still covers the home area, but loses two stack words.
            data[at + 11] = 4
            image.write_bytes(data)
            result = subprocess.run(cmd, check=False, capture_output=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"TypeMismatch", result.stdout)
            self.assertRegex(result.stdout, rb"frame_(mixed|transform)0")
