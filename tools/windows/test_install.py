# Copyright 2026 TOS Network
"""Exercise the preview installer with inert bytes and no compiler."""

import hashlib
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

SCRIPT = Path(__file__).with_name("install-preview.ps1")
SHELL = shutil.which("powershell.exe" if os.name == "nt" else "pwsh")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def fixture():
    files = dict.fromkeys(
        (
            "build.ps1",
            "example/src/main.rt",
            "example/expected.txt",
            "LICENSE",
            "NOTICE",
            "README.md",
        ),
        b"fixture",
    )
    files["rattle.exe"] = b"not executable"
    files["VERSION"] = (
        f"experimental x86_64-windows unproved\nsource {'a' * 40}\ncompiler {digest(files['rattle.exe'])}\n"
    ).encode()
    rows = []
    for key in ["core", "os", "access", "global", "alloc", "heap", "std"]:
        path = f"library/{key}/src/lib.rt"
        files[path] = b""
        rows.append(f"{key}={path}\n")
    files["libraries.txt"] = "".join(rows).encode()
    files["SHA256SUMS"] = "".join(
        f"{digest(data)}  {name}\n" for name, data in files.items()
    ).encode()
    return files


@unittest.skipUnless(SHELL, "PowerShell required")
class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="kit test ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.archive = self.root / "preview.zip"
        self.destination = self.root / "测试 preview"

    def invoke(self, entries, *, error=None, install=False, checksum=None):
        with ZipFile(self.archive, "w") as package:
            for name, data in entries.items():
                package.writestr("rattle-x64-windows/" + name, data)
        mode = ["-Destination", self.destination] if install else ["-VerifyOnly"]
        result = subprocess.run(
            [
                SHELL,
                "-NoProfile",
                "-NonInteractive",
                "-File",
                SCRIPT.resolve(),
                "-Archive",
                self.archive,
                "-Sha256",
                checksum or digest(self.archive.read_bytes()),
                *mode,
            ],
            check=False,
            capture_output=True,
            timeout=60,
            cwd=self.root,
            env=dict(
                os.environ,
                TMP=str(self.root),
                TEMP=str(self.root),
                TMPDIR=str(self.root),
            ),
        )
        if error:
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(error.encode(), result.stderr)
        else:
            self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse(list(self.root.glob("rt-*")))

    def test_archive(self):
        self.invoke(fixture())
        self.invoke(fixture(), checksum="0" * 64, error="Incorrect archive digest")
        for path, reason in [
            ("rattle.exe", "File changed"),
            ("RATTLE.EXE", "Invalid archive path"),
            ("../extra", "Invalid archive path"),
            ("extra", "Unlisted files"),
        ]:
            with self.subTest(path=path):
                self.invoke({**fixture(), path: b"changed"}, error=reason)
        self.assertFalse(self.destination.exists())

    @unittest.skipUnless(os.name == "nt", "native x64 Windows installation")
    def test_install(self):
        files = fixture()
        self.invoke(
            {**files, "rattle.exe": b"changed"}, error="File changed", install=True
        )
        self.assertFalse(self.destination.exists())
        self.invoke(files, install=True)
        self.invoke(files, install=True, error="Choose a new path")
        for name, data in files.items():
            self.assertEqual((self.destination / name).read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
