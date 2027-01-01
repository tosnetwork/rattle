# Copyright 2026 TOS Network
"""Check the driver-only source projection used by the ARM64 bootstrap."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from arm_stage import stage_driver, stage_interpreter


class InterpreterTests(unittest.TestCase):
    def test_preserves_production_source(self):
        source = (
            Path(__file__).resolve().parents[2]
            / "rattle/compiler/interpreter/src/machine/memory.rt"
        )
        original = source.read_bytes().replace(b"\r\n", b"\n")
        prefix, marker, tests = original.partition(b"#[test]\n")
        self.assertEqual((marker + tests).count(b"#[test]\n"), 10)
        self.assertIn(b"pub(crate) fn find_exposed", prefix)
        with TemporaryDirectory() as tmp:
            copy = Path(tmp) / "memory.rt"
            copy.write_bytes(original)
            stage_interpreter(copy)
            self.assertEqual(copy.read_bytes(), prefix)
            for invalid in (
                prefix,
                original + b"fn live() {}\n",
                original.replace(marker, b"", 1),
            ):
                copy.write_bytes(invalid)
                with self.assertRaises(ValueError):
                    stage_interpreter(copy)
                self.assertEqual(copy.read_bytes(), invalid)


class DriverTests(unittest.TestCase):
    def test_reverse_expansion_keeps_body_and_break(self):
        source = (
            Path(__file__).resolve().parents[2]
            / "rattle/compiler/driver/src/checked.rt"
        )
        original = source.read_text(encoding="utf-8")
        line = "        for (id, arm, binding) in self.unreachable.iter_mut().rev() {\n"
        prefix, found, suffix = original.partition(line)
        self.assertEqual(found, line)
        self.assertIn("if *id != item {\n                break;", suffix)
        with TemporaryDirectory() as tmp:
            copy = Path(tmp) / "checked.rt"
            copy.write_bytes(original.encode())
            stage_driver(copy)
            self.assertEqual(
                copy.read_bytes(),
                (
                    prefix
                    + "        for index in (0usize..self.unreachable.len()).rev() {\n"
                    + "            let (id, arm, binding) = &mut self.unreachable.as_mut_slice()[index];\n"
                    + suffix
                ).encode(),
            )
            for changed in (prefix + suffix, original + line):
                copy.write_bytes(changed.encode())
                with self.assertRaises(ValueError):
                    stage_driver(copy)
                self.assertEqual(copy.read_bytes(), changed.encode())


class LibraryTests(unittest.TestCase):
    def test_only_known_resolver_is_projected(self):
        from arm_stage import stage_dns

        source = (
            (
                Path(__file__).resolve().parents[2]
                / "rattle/library/std/src/net/dns/settings.rt"
            )
            .read_bytes()
            .replace(b"\r\n", b"\n")
        )
        old = b"            Ok(text) => Ok(Resolver::parse(text.as_slice())),"
        with TemporaryDirectory() as tmp:
            settings = Path(tmp) / "settings.rt"
            edits = Path(tmp) / "Edits.ps1"
            settings.write_bytes(source)
            edits.write_bytes(old)
            stage_dns(settings, edits)
            self.assertIn(b"/proc/net/if_inet6", edits.read_bytes())
            self.assertIn(edits.read_bytes(), source)
            self.assertEqual(settings.read_bytes(), source)
            for script, text in (
                (b"", source),
                (old * 2, source),
                (old, source + b" "),
            ):
                edits.write_bytes(script)
                settings.write_bytes(text)
                with self.assertRaises(ValueError):
                    stage_dns(settings, edits)
                self.assertEqual(edits.read_bytes(), script)


class NativeToolTests(unittest.TestCase):
    def test_tools_only_publishes_pinned_reader(self):
        windows = Path(__file__).resolve().parent
        installer = (windows / "arm_llvm.ps1").read_text(encoding="utf-8")
        before_return, stop, _ = installer.partition("if ($ToolsOnly) { return }")
        self.assertTrue(stop)
        self.assertIn("$bin >> $env:GITHUB_PATH", before_return)
        self.assertIn("ARM_READER=$reader", before_return)
        workflow = (
            windows.parents[1] / ".github/workflows/windows-stage0.yml"
        ).read_text(encoding="utf-8")
        consumer = workflow.split("  backend:\n    needs: proof", 1)[1]
        check = consumer.index("$actual -ine $env:ARM_READER")
        self.assertLess(consumer.index("-ToolsOnly"), check)
        self.assertLess(check, consumer.index("-DriverInput"))
