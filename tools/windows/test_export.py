# Copyright 2026 TOS Network
"""Exercise the archive format without requiring permission to create links."""

import stat
import subprocess
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from export import export, materialize


class ExportTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.tree = self.root / "out with spaces"

    def unpack(self, links):
        path = self.root / "repo.zip"
        with ZipFile(path, "w") as archive:
            archive.writestr("src/", "")
            archive.writestr("src/Proof.antt", "ℕ\n".encode())
            for name, target in links.items():
                item = ZipInfo(name)
                item.create_system = 3
                item.external_attr = (stat.S_IFLNK | 0o777) << 16
                archive.writestr(item, target)
        with ZipFile(path) as archive:
            return materialize(archive, self.tree)

    def test_files_chains_and_directories(self):
        count = self.unpack({"src/A": "../src/Proof.antt", "B": "src/A", "lib": "src"})
        self.assertEqual(count, 3)
        for name in ["lib/A", "src/A", "B", "lib/Proof.antt"]:
            self.assertEqual((self.tree / name).read_bytes(), "ℕ\n".encode())
        self.assertFalse(any(f.is_symlink() for f in self.tree.rglob("*")))

    def test_rejects_invalid_links(self):
        cases = [
            ("../../outside", "link leaves the tree"),
            ("/absolute", "invalid link"),
            ("C:/x", "invalid link"),
            ("missing", "unresolved link"),
            ("link", "cycle at src/link"),
            (".", "cycle at src"),
        ]
        for index, (target, reason) in enumerate(cases):
            self.tree = self.root / f"case-{index}"
            with (
                self.subTest(target=target),
                self.assertRaisesRegex(ValueError, reason),
            ):
                self.unpack({"src/link": target})

    def test_git_without_symlinks(self):
        repo = self.root / "repo"
        repo.mkdir()

        def git(*args, data=None):
            return (
                subprocess.run(
                    ["git", "-C", repo, *args],
                    input=data,
                    capture_output=True,
                    check=True,
                )
                .stdout.decode()
                .strip()
            )

        git("init", "-q")
        git("config", "core.symlinks", "false")
        git("config", "core.autocrlf", "true")
        for mode, name, data in [
            ("100644", "lib/Proof.antt", "ℕ\n"),
            ("120000", "src/link.antt", "../lib/Proof.antt"),
            ("120000", "copies", "src"),
        ]:
            blob = git("hash-object", "-w", "--stdin", data=data.encode())
            git("update-index", "--add", "--cacheinfo", mode, blob, name)
        git(
            "-c",
            "user.name=Test",
            "-c",
            "user.email=test@example.org",
            "-c",
            "commit.gpgsign=false",
            "commit",
            "-qm",
            "fixture",
        )
        git("checkout-index", "-a")
        link = repo / "src/link.antt"
        self.assertFalse(link.is_symlink())
        link.write_bytes(b"local edits")
        export(repo, self.tree)
        self.assertEqual((self.tree / "copies/link.antt").read_bytes(), "ℕ\n".encode())
        self.assertEqual(link.read_bytes(), b"local edits")

    def test_no_overwrite(self):
        self.tree.mkdir()
        (self.tree / "keep").touch()
        with self.assertRaises(FileExistsError):
            export(self.root, self.tree)
        self.assertTrue((self.tree / "keep").exists())
