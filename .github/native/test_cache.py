# Copyright 2026 TOS Network
"""Synthetic identity controls for the native cache replay."""

import unittest

from cache import check_ids, check_stamps


class Identity(unittest.TestCase):
    def setUp(self):
        self.ids = {
            "regular": "a" * 32,
            "updated": "b" * 32,
            "checker": "c" * 32,
            "noid": None,
        }
        self.stamps = {}
        for label, group in [
            ("regular", ["cold", "warm", "restored", "rollback", "rollback-warm"]),
            ("updated", ["changed", "changed-warm"]),
            ("checker", ["checker", "checker-warm"]),
        ]:
            source = "src-edited" if label == "checker" else "src-original"
            for key in group:
                self.stamps[key] = source + ".bid-" + self.ids[label]
        for i in (1, 2):
            self.stamps[f"missing{i}"] = f"src-original.unidentified-{i}"

    def test_separate_source_and_linker(self):
        check_stamps(self.stamps)
        check_ids(self.stamps, self.ids)
        for stamp in [
            "src-original.bid-" + self.ids["checker"],
            "src-edited.bid-" + self.ids["updated"],
        ]:
            with self.subTest(stamp=stamp), self.assertRaises(RuntimeError):
                check_stamps(self.stamps | {"checker": stamp, "checker-warm": stamp})

    def test_wrong_uuid(self):
        for name in self.ids:
            with self.subTest(name=name), self.assertRaises(RuntimeError):
                check_ids(self.stamps, self.ids | {name: "d" * 32})

    def test_recovery(self):
        for tag in ("rollback", "rollback-warm", "checker-warm", "missing1"):
            bad = (
                self.stamps["missing2"] if tag == "missing1" else self.stamps["changed"]
            )
            with self.subTest(tag=tag), self.assertRaises(RuntimeError):
                check_stamps(self.stamps | {tag: bad})


class Fallback(unittest.TestCase):
    def test_zero_only_named_uuid(self):
        from cache import zero_uuid

        uuid = bytes(range(16))
        command = bytes.fromhex("1b00000018000000")
        data = uuid + command + uuid + b"tail"
        self.assertEqual(
            zero_uuid(data, uuid.hex()), uuid + command + bytes(16) + b"tail"
        )
        for bad in (uuid, data + data, data[:-5]):
            with self.assertRaises(RuntimeError):
                zero_uuid(bad, uuid.hex())
