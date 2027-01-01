# Copyright 2026 TOS Network
"""Exercise the cross-host input and result checks without invoking a compiler."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import checkout
import verify_checkout as checker


class FixtureTransfer(unittest.TestCase):
    def test_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "project"
            project.mkdir()
            (project / "A.antt").write_bytes("ℕ\n".encode())
            (project / "antt-project.json").write_bytes(b"{}\n")
            expected = checkout.fixture_inputs(project)
            replay = checkout.replay_fixture({"inputs": expected}, project, root)
            self.assertEqual(checkout.fixture_inputs(replay), expected)
            for change in [
                {},
                {"A.antt": "ℕ\r\n"},
                {**expected, "../extra.antt": ""},
                {**expected, "A.antt": "ℕ\r\n"},
            ]:
                with self.assertRaisesRegex(RuntimeError, "input mismatch"):
                    checkout.replay_fixture({"inputs": change}, project, root)

    def test_revision_specific_reference(self):
        from revision import REV

        current = {
            "paths": 59450,
            "links": 1281,
            "sources": 41194,
            "source_sha256": "ea0ec39c723bfcea74aaac64501753d602e74ed7d2621a88ac9e3142f47247df",
            "commit": REV,
            "fixtures": {},
        }
        checker.verify(current)
        for old in checker.COMMITS:
            checker.verify(dict(checker.REFERENCE, commit=old, fixtures={}))
            with self.assertRaises(ValueError):
                checker.verify({**current, "commit": old})
        for name, value in checker.REFERENCE.items():
            if current[name] != value:
                with self.subTest(name=name), self.assertRaises(ValueError):
                    checker.verify({**current, name: value})

    def test_pair(self):
        source = dict(
            checker.CURRENT,
            commit=checker.REV,
            host="Windows-test",
            wine_environment=False,
            git="git version 2.51.2.windows.1",
            symlinks=False,
            autocrlf=True,
            inputs={str(i): "" for i in range(60)},
            fixtures={},
        )
        result = dict(
            source,
            host="Linux-test",
            symlinks=True,
            autocrlf=False,
            replayed_from=source["host"],
            input_count=60,
            input_sha256=checker.input_hash(source["inputs"]),
        )
        del result["inputs"]
        # Test pair metadata independently of the actual declaration digest.
        with (
            patch.object(checker, "FIXTURES", checker.input_hash({})),
            patch.object(checker, "INPUTS", result["input_sha256"]),
        ):
            checker.verify_pair(source, result)
            changed = {**source["inputs"], "0": "changed"}
            with self.assertRaisesRegex(ValueError, "reference incr inputs"):
                checker.verify_pair(
                    {**source, "inputs": changed},
                    {**result, "input_sha256": checker.input_hash(changed)},
                )
            for key, value in [
                ("host", "Windows-test"),
                ("commit", min(checker.COMMITS)),
                ("replayed_from", "other"),
                ("input_count", 59),
                ("symlinks", False),
                ("autocrlf", True),
                ("input_sha256", "changed"),
            ]:
                with self.subTest(key=key), self.assertRaises(ValueError):
                    checker.verify_pair(source, {**result, key: value})
            for key, value in [
                ("host", "Linux-test"),
                ("autocrlf", False),
                ("git", "git version 2.51.2"),
                ("symlinks", True),
                ("inputs", None),
                ("wine_environment", True),
                ("wine_environment", None),
            ]:
                with self.assertRaises(ValueError):
                    checker.verify_pair({**source, key: value}, result)


if __name__ == "__main__":
    unittest.main()
