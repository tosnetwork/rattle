# Copyright 2026 TOS Network
"""Check the driver-only source projection used by the ARM64 bootstrap."""

import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from arm_stage import prepare_expression, stage_driver, stage_interpreter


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


class ArithmeticTests(unittest.TestCase):
    def test_expression_mounts(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            config = root / "arm64-model/arm64-mir/antt-project.json"
            config.parent.mkdir(parents=True)
            mounts = {"arm64": "../arm64"}
            for name in ("integers", "ieee", "language"):
                src = root / "rattle/logic/semantics" / name
                src.mkdir(parents=True)
                (src / "sample").write_text(name)
                if name != "ieee":
                    mounts["Rattle" + name.title()] = (
                        "../../rattle/logic/semantics/" + name
                    )
            config.write_text(json.dumps({"mounts": mounts}))
            prepare_expression(root)
            actual = json.loads(config.read_bytes())["mounts"]
            self.assertEqual(actual["arm64"], "../arm64")
            for name in ("Language", "Integers"):
                self.assertEqual(
                    (config.parent / actual["Rattle" + name] / "sample").read_text(),
                    name.lower(),
                )
            self.assertEqual((root / "logic/semantics/ieee/sample").read_text(), "ieee")
            with self.assertRaisesRegex(ValueError, "unexpected RattleLanguage"):
                prepare_expression(root)
