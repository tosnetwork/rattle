# Copyright 2026 TOS Network
"""Exercise the archive boundary with an inert PE header."""

import shutil
import subprocess
import unittest
from pathlib import Path
from struct import pack_into
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from arm_package import CRATES, NAME, contents
from package import archive, digest


class ArmPackageTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory(prefix="kit 文件 ")
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        build = self.root / "rattle/windows-arm64/build"
        self.command = build / "command-probe"
        self.kit = self.command / "Rattle ARM64"
        for path in ("LICENSE", "NOTICE", "rattle/LICENSE", "rattle/NOTICE"):
            file = self.root / path
            file.parent.mkdir(exist_ok=True, parents=True)
            file.write_bytes(b"fixture")
        (build / "library-probe").mkdir(parents=True)
        (build / "library-probe/use_std.rt").write_bytes(b"fixture")
        library = self.kit / "library"
        library.mkdir(parents=True)
        (library / "crates.txt").write_bytes(CRATES.encode())
        for row in CRATES.splitlines():
            path = library / row.split("=")[1].split(",")[0]
            path.parent.mkdir()
            path.write_bytes(b"fixture")
        self.image = bytearray(512)
        self.image[:2] = b"MZ"
        pack_into("<I", self.image, 60, 64)
        self.image[64:70] = b"PE\0\0\x64\xaa"
        pack_into("<H", self.image, 88, 0x20B)
        pack_into("<I", self.image, 104, 4096)
        self.write_images()

    def write_images(self):
        for name in (
            "first.exe",
            "command-2.exe",
            "command-3.exe",
            "Rattle ARM64/rattle.exe",
        ):
            (self.command / name).write_bytes(self.image)

    def test_rejections(self):
        (self.command / "command-2.exe").write_bytes(b"changed")
        with self.assertRaisesRegex(ValueError, "generation differs"):
            contents(self.root, "a" * 40)
        self.image[68:70] = b"\x64\x86"
        self.write_images()
        with self.assertRaisesRegex(ValueError, "ARM64 PE"):
            contents(self.root, "a" * 40)
        self.image[68:70] = b"\x64\xaa"
        self.write_images()
        (self.kit / "library/std/lib.rt").unlink()
        with self.assertRaisesRegex(ValueError, "missing library std"):
            contents(self.root, "a" * 40)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 required")
    def test_handoff(self):
        entries = contents(self.root, "a" * 40)
        package = self.root / "preview.zip"
        archive(package, entries, root=NAME)
        second = self.root / "again.zip"
        archive(second, entries, root=NAME)
        self.assertEqual(package.read_bytes(), second.read_bytes())
        with ZipFile(package) as zipped:
            self.assertEqual(
                set(zipped.namelist()), {f"{NAME}/{key}" for key in entries}
            )
        script = Path(__file__).with_name("accept-arm-preview.ps1")

        def verify(path, expected):
            return subprocess.run(
                [
                    "pwsh",
                    "-NoProfile",
                    "-File",
                    script,
                    "-Archive",
                    path,
                    "-Revision",
                    "a" * 40,
                    "-Digest",
                    expected,
                    "-VerifyOnly",
                ],
                check=False,
                capture_output=True,
                timeout=45,
            )

        valid = verify(package, digest(package.read_bytes()))
        self.assertEqual(valid.returncode, 0, valid.stderr)
        self.assertIn(b"Archive hash mismatch", verify(package, "0" * 64).stderr)
        entries["library/core/lib.rt"] = b"changed"
        altered = self.root / "altered.zip"
        archive(altered, entries, root=NAME)
        result = verify(altered, digest(altered.read_bytes()))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(b"Changed library/core/lib.rt", result.stderr)

    @unittest.skipUnless(shutil.which("pwsh"), "PowerShell 7 required")
    def test_consumer_status(self):
        # Stand in for the ARM host and native calls only. A child pwsh
        # returns the Vec status so the Actions wrapper sees the real exit code.
        kit = self.root / "preview.zip"
        archive(kit, contents(self.root, "a" * 40), root=NAME)
        consumer = Path(__file__).with_name("accept-arm-preview.ps1")
        source = consumer.read_text(encoding="utf-8")
        self.assertIn("client 文件", source)
        self.assertIn("移动 Rattle ARM64", source)
        lines = []
        for line in source.splitlines():
            if line.startswith("if (!$VerifyOnly -and"):
                line = line.replace("!$VerifyOnly", "$false")
            if line.strip().startswith('& "$kit/rattle.exe" build'):
                self.assertIn("build @flags --unproved", line)
                line = """
                Write-Host "probe $name flags=[$flags]"
                Copy-Item -LiteralPath "$kit/rattle.exe" -Destination "$name.exe"
                $global:LASTEXITCODE = 0
                """
            if line.strip() == '& "$client/$name.exe"':
                line = "& (Get-Process -Id $PID).Path -NoProfile -Command 'exit 42'"
            lines.append(line)
        script = self.root / "consumer.ps1"
        probe = "\n".join(lines)
        script.write_text(probe, encoding="utf-8")
        wrapper = self.root / "wrapper.ps1"
        wrapper.write_text(
            "$ErrorActionPreference = 'Stop'\n"
            "& ./consumer.ps1 -Archive ./preview.zip -Revision "
            + "a" * 40
            + " -Digest "
            + digest(kit.read_bytes())
            + "\nexit $LASTEXITCODE\n",
            encoding="utf-8",
        )
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-File", wrapper],
            cwd=self.root,
            capture_output=True,
            check=False,
            timeout=45,
        )
        for mode, flag in (("dev", ""), ("baseline", "--baseline"), ("O3", "-O3")):
            for location in ("original", "relocated"):
                self.assertIn(
                    f"probe {location}-{mode} flags=[{flag}]".encode(),
                    result.stdout,
                    result.stderr,
                )
            self.assertIn(
                f"{mode} relocation matched".encode(), result.stdout, result.stderr
            )
        self.assertEqual(result.returncode, 0, result.stderr)
        # Change just one byte past the inert header in the last image.
        script.write_text(
            probe.replace(
                "$global:LASTEXITCODE = 0",
                """if ($name -eq 'relocated-O3') {
                    $bytes = [IO.File]::ReadAllBytes("$client/$name.exe")
                    $bytes[-1] = $bytes[-1] -bxor 1
                    [IO.File]::WriteAllBytes("$client/$name.exe", $bytes)
                }
                $global:LASTEXITCODE = 0""",
            ),
            encoding="utf-8",
        )
        changed = subprocess.run(
            ["pwsh", "-NoProfile", "-File", wrapper],
            cwd=self.root,
            capture_output=True,
            check=False,
            timeout=45,
        )
        self.assertNotEqual(changed.returncode, 0)
        self.assertIn(b"Relocation changed the O3 sample executable", changed.stderr)
