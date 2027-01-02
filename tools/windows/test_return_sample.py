# Copyright 2026 TOS Network
"""Replay against real Dev and Baseline images. Never execute modified files."""

import os
import subprocess
import sys
import unittest
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory

from acceptance import check_linked_runtime
from build_runtime import read_routines


@unittest.skipUnless(
    all(os.getenv(name) for name in ("RETURN_IMAGE", "RETURN_BLOBS", "RETURN_ANTT")),
    "requires Dev return image, generated runtime and AnTT",
)
class TestReturn(unittest.TestCase):
    def test_linked_result(self):
        image = Path(os.environ["RETURN_IMAGE"])
        blobs = Path(os.environ["RETURN_BLOBS"])
        data = image.read_bytes()
        start, dispatch = check_linked_runtime(data, read_routines(blobs))
        opt = unpack_from("<I", data, 60)[0] + 24
        text = unpack_from("<I", data, opt + 292)[0]
        call = start - 7 + 2134
        cases = (
            ("mov opcode", text, "TypeMismatch: in `returnBody0`"),
            ("ret opcode", text + 5, "TypeMismatch: in `returnBody0`"),
            ("result", text + 1, "TypeMismatch: in `returnBody0`"),
            ("main", call + 1, "TacticRefused: in `returnCalls0`"),
            ("dispatch", call + 19, "TacticRefused: in `returnCalls0`"),
            ("selector", call + 9, "ValueError: unexpected main or exit call"),
            (
                "handler",
                dispatch + 1610,
                "ValueError: expected one linked dispatch routine",
            ),
        )
        self.replay(image, "--return-sample", cases)

    def test_wrong_specification(self):
        from functools import partial
        from unittest.mock import patch

        from check_mapping import check

        original = Path(__file__).with_name("return_spec.antt").read_bytes()
        self.assertEqual(original.count(b"expected = 3"), 1)
        changed = original.replace(b"expected = 3", b"expected = 7")
        capture = partial(subprocess.run, capture_output=True, timeout=300)
        dev = Path(os.environ["RETURN_IMAGE"])
        for image, baseline in ((dev, False), (dev.with_name("baseline.exe"), True)):
            with (
                self.subTest(image=image),
                patch("check_mapping.subprocess.run", capture),
                self.assertRaises(subprocess.CalledProcessError) as raised,
            ):
                check(
                    Path(os.environ["RETURN_ANTT"]).resolve(),
                    [image],
                    heap=Path(os.environ["RETURN_BLOBS"]),
                    return_sample=not baseline,
                    baseline_return=baseline,
                    contract_spec=changed,
                )
            log = raised.exception.stdout + raised.exception.stderr
            self.assertEqual(raised.exception.returncode, 1, log)
            self.assertIn(b"TypeMismatch: in `exitRequest0`", log)
            self.assertIn(b"1 rejected, 0 with holes", log)

    def test_reversed_displacement(self):
        from functools import partial
        from unittest.mock import patch

        from check_mapping import check
        from leaf_fetch import fetch_claim

        def reverse(data, index, call, body, offset, value):
            # Only the file premises change. The PE and decoded operand stay intact.
            raw = bytearray(data)
            raw[call + 1 : call + 5] = reversed(raw[call + 1 : call + 5])
            return fetch_claim(raw, index, call, body, offset, value)

        capture = partial(subprocess.run, capture_output=True, timeout=300)
        with (
            patch("leaf_fetch.fetch_claim", reverse),
            patch("check_mapping.subprocess.run", capture),
            self.assertRaises(subprocess.CalledProcessError) as raised,
        ):
            check(
                Path(os.environ["RETURN_ANTT"]).resolve(),
                [Path(os.environ["RETURN_IMAGE"])],
                heap=Path(os.environ["RETURN_BLOBS"]),
                return_sample=True,
            )
        log = raised.exception.stdout + raised.exception.stderr
        self.assertEqual(raised.exception.returncode, 1, log)
        self.assertIn(b"TypeMismatch: in `leafFetch0`", log)
        self.assertIn(b"was not checked: exitRequest0", log)
        self.assertIn(b"2 rejected, 0 with holes", log)

    def test_exit_dispatch(self):
        self.check_dispatch(
            (
                # Change only the exit theorem's premise about the MOV immediate.
                (None, 3, 7, b"exitRequest0"),
                (1611, 250, 194, b"exitRequest0"),
                (1614, 193, 192, b"exitRequest0"),  # MOV RAX instead of RCX
                (1615, 255, 254, b"exitRequest0"),  # pseudo-handle -2
                (1621, 151, 150, b"exitRequest0"),
                (1627, 11, 10, b"exitRequest0"),  # missing UD2
                (288, 202, 231, b"exitChoice0"),
                (1622, 176, 184, b"exitWord0"),
            )
        )

    def test_early_exit_alias(self):
        # Redirect the earlier 202 case to the same handler and match 231.
        # The final destination stays correct but the taken branch changes.
        self.check_dispatch(
            (
                (
                    288,
                    bytes.fromhex("ca0000000f84c602"),
                    bytes.fromhex("e70000000f842005"),
                    b"exitChoice0",
                ),
            )
        )

    def test_dispatch_setup(self):
        self.check_dispatch(
            (
                (-5, 13, 21, b"exitRequest0"),  # LEA RDX rather than RCX
                (-4, None, 1, b"exitRequest0"),  # adjacent runtime cell
                (14, 205, 141, b"exitRequest0"),  # scale index by four
                (21, 225, 226, b"exitRequest0"),  # exchange RDX
                (25, 192, 200, b"exitRequest0"),  # wrong stack reservation
                (178, 16, 24, b"exitRequest0"),  # shifted import base
            )
        )

    def test_dispatch_spills(self):
        self.check_dispatch(
            (
                (31, 92, 84, b"spillRun0"),  # save R10 instead of R11
                (38, 104, 96, b"spillRun0"),  # overwrite first save
                (123, 127, 111, b"spillRun0"),  # load instead of store
                (171, 32, 48, b"spillRun0"),  # last XMM save in scratch
            )
        )

    def test_wrong_dispatch_stack(self):
        import dispatch_entry

        self.reject_projection_change(
            dispatch_entry, "swapped.0 - 448", "swapped.1 - 448", 1, b"dispatchStack0"
        )

    def test_exit_stack_layout(self):
        import dispatch_entry

        for old, new in (
            ("size + 520", "size + 519"),  # one return byte overlaps the image
            ("16 * blocks - 64", "16 * blocks - 56"),  # misaligned thread block
            ("32 < blocks", "31 < blocks"),  # room for spills but no push
        ):
            with self.subTest(old=old):
                self.reject_projection_change(
                    dispatch_entry, old, new, 1, b"exitStack0"
                )

    def test_exit_tls_reads(self):
        import dispatch_entry

        for old, new in (
            ("current (cell + i)", "current (cell + 1 + i)"),
            ("current (addr + i)", "current (addr + 1 + i)"),
        ):
            with self.subTest(old=old):
                self.reject_projection_change(
                    dispatch_entry, old, new, 1, b"tlsAcross0", b"exitTls0"
                )

    def test_tls_stack_overlap(self):
        import dispatch_entry

        # Allow a one-byte overlap at either end of the stack write range.
        for old, new in (
            ("tls_slot gs raw + 8 ≤ lo", "tls_slot gs raw + 7 ≤ lo"),
            ("hi ≤ tls_slot gs raw", "hi ≤ tls_slot gs raw + 1"),
        ):
            with self.subTest(old=old):
                self.reject_projection_change(
                    dispatch_entry, old, new, 1, b"tlsAcross0"
                )

    def test_spill_outside_frame(self):
        import dispatch_spills

        # Keep the instruction bytes fixed. Move the last 16-byte write
        # across the end of the 448-byte frame in both the claim and proof.
        self.reject_projection_change(
            dispatch_spills, "16 (sp + 288)", "16 (sp + 440)", 4, b"spillRun0"
        )

    def reject_projection_change(self, module, old, new, count, failure, *others):
        from functools import partial
        from unittest.mock import patch

        from check_mapping import check

        projection = module.projection

        def changed(*args):
            model = projection(*args)
            self.assertEqual(model.count(old), count)
            return model.replace(old, new)

        capture = partial(subprocess.run, capture_output=True, timeout=300)
        with (
            patch.object(module, "projection", changed),
            patch("check_mapping.subprocess.run", capture),
            self.assertRaises(subprocess.CalledProcessError) as raised,
        ):
            check(
                Path(os.environ["RETURN_ANTT"]).resolve(),
                [Path(os.environ["RETURN_IMAGE"]).with_name("baseline.exe")],
                heap=Path(os.environ["RETURN_BLOBS"]),
                baseline_return=True,
            )
        log = raised.exception.stdout + raised.exception.stderr
        self.assertEqual(raised.exception.returncode, 1, log)
        for name in (failure, *others):
            self.assertIn(b"in `" + name + b"`", log)
        self.assertIn(b"was not checked: exitRequest0", log)
        self.assertIn(f"{2 + len(others)} rejected, 0 with holes".encode(), log)

    def check_dispatch(self, cases):
        from functools import partial
        from unittest.mock import patch

        from check_mapping import check
        from exit_route import route
        from leaf_fetch import fetch_inputs

        capture = partial(subprocess.run, capture_output=True, timeout=300)
        for offset, expected, changed, failure in cases:
            with self.subTest(offset=offset):
                # Mutate the model input after runtime digest validation.
                def alter(
                    data,
                    index,
                    call,
                    dispatch,
                    iat,
                    main,
                    back,
                    baseline,
                    pos=offset,
                    old=expected,
                    new=changed,
                ):
                    raw = bytearray(data)
                    if pos is None:
                        self.assertEqual(raw[main + 1], old)
                        raw[main + 1] = new
                        inputs = fetch_inputs(raw, index, call, main)
                        with patch("exit_route.fetch_inputs", return_value=inputs):
                            return route(
                                data, index, call, dispatch, iat, main, back, baseline
                            )
                    if old is None:
                        raw[dispatch + pos] ^= new
                        return route(
                            raw, index, call, dispatch, iat, main, back, baseline
                        )
                    width = len(old) if isinstance(old, bytes) else 1
                    start = dispatch + pos
                    if isinstance(old, bytes):
                        self.assertEqual(raw[start : start + width], old)
                        self.assertEqual(len(new), width)
                        raw[start : start + width] = new
                    else:
                        self.assertEqual(raw[start], old)
                        raw[start] = new
                    return route(raw, index, call, dispatch, iat, main, back, baseline)

                with (
                    patch("return_sample.route", alter),
                    patch("check_mapping.subprocess.run", capture),
                    self.assertRaises(subprocess.CalledProcessError) as raised,
                ):
                    check(
                        Path(os.environ["RETURN_ANTT"]).resolve(),
                        [Path(os.environ["RETURN_IMAGE"])],
                        heap=Path(os.environ["RETURN_BLOBS"]),
                        return_sample=True,
                    )
                log = raised.exception.stdout + raised.exception.stderr
                self.assertEqual(raised.exception.returncode, 1, log)
                self.assertIn(b"in `" + failure + b"`", log)
                if failure == b"exitRequest0":
                    self.assertIn(b"1 rejected, 0 with holes", log)
                    continue
                if failure in (b"exitChoice0", b"spillRun0"):
                    self.assertIn(b"was not checked: exitRequest0", log)
                else:
                    self.assertIn(b"in `exitRequest0`", log)
                self.assertIn(b"2 rejected, 0 with holes", log)

    def test_wrong_frame_restore(self):
        # Change the execution rule only, leaving the decoder intact.
        self.reject_frame_change(
            "restoreSp = Lea Rsp (addr Rbp (pos 8))",
            "restoreSp = Lea Rsp (addr Rbp (pos 0))",
            b"finish_ok",
            b"frame_run",
        )

    def test_wrong_taken_jump(self):
        # Change only the taken JL edge. Both normal exits stay unchanged.
        self.reject_frame_change(
            "cond taken (displace next off) next",
            "cond taken (displace (next + 1) off) next",
            b"frameFetch0",
            b"exitRequest0",
        )

    def test_wrong_ret_precondition(self):
        # Leave the RET destination and execution unchanged. Check a
        # different stack word only in its execution precondition.
        self.reject_frame_change(
            "CanExecute Ret _ s = IsUserAddress (load 8 (s.register Rsp) s.bytes)",
            "CanExecute Ret _ s = IsUserAddress (load 8 (s.register Rsp + 8) s.bytes)",
            b"frame_returns",
            b"exitRequest0",
        )

    def test_wrong_entry_stack(self):
        # Supply the caller's stack instead of the nested stack at CMP.
        self.reject_frame_change(
            "state (s - 96) (s - 104) (s - 184) d",
            "state s (s - 104) (s - 184) d",
            b"frame_entries",
            b"exitRequest0",
        )

    def test_wrong_guard_register(self):
        # The saved frame base is higher than the candidate stack pointer.
        # Both would pass on this path, but only RAX is the CMP operand.
        self.reject_frame_change(
            "flip_sign (candidate.register Rax)",
            "flip_sign (candidate.register Rbp)",
            b"candidateBelow_ok",
            b"frameFetch0, exitRequest0 (via frameFetch0)",
        )

    def test_wrong_frame_pc(self):
        # Keep the bytes, decoder and stack model intact. Shift only the
        # instruction pointer used by the projected destination rule.
        self.reject_frame_change(
            "destination i next (core (state sp 0 0 m))",
            "destination i (next + 1) (core (state sp 0 0 m))",
            b"frameFetch0",
            b"exitRequest0",
        )

    def test_wrong_frame_decoder(self):
        # Keep both the PE and the execution rule intact. Decode the
        # restore as a different instruction of the same length.
        self.reject_frame_change(
            "(4, operation (Lea Rsp (addr Rbp (pos 8))))",
            "(4, operation (Lea Rsp (addr Rbp (pos 0))))",
            b"frameFetch0",
            b"exitRequest0",
        )

    def reject_frame_change(self, old, new, failure, dependent):
        from functools import partial
        from unittest.mock import patch

        from check_mapping import check
        from leaf_step import leaf_source

        source = leaf_source(frames=True)
        self.assertEqual(source.count(old), 1)
        wrong = source.replace(old, new)
        capture = partial(subprocess.run, capture_output=True, timeout=300)
        with (
            patch("leaf_step.leaf_source", return_value=wrong),
            patch("check_mapping.subprocess.run", capture),
            self.assertRaises(subprocess.CalledProcessError) as raised,
        ):
            check(
                Path(os.environ["RETURN_ANTT"]).resolve(),
                [Path(os.environ["RETURN_IMAGE"]).with_name("baseline.exe")],
                heap=Path(os.environ["RETURN_BLOBS"]),
                baseline_return=True,
            )
        log = raised.exception.stdout + raised.exception.stderr
        self.assertEqual(raised.exception.returncode, 1, log)
        self.assertIn(b"in `" + failure + b"`", log)
        self.assertIn(b"not checked: " + dependent, log)

    def test_baseline_file_operand(self):
        # First byte of the inner call displacement.
        self.reject_file_change(96 + 27)

    def test_baseline_trap_byte(self):
        # Final UD2 byte at the common trap.
        self.reject_file_change(2336 + 2, trap=True)

    def reject_file_change(self, offset, *, trap=False):
        from functools import partial
        from unittest.mock import patch

        from check_mapping import check

        image = Path(os.environ["RETURN_IMAGE"]).with_name("baseline.exe")
        data = image.read_bytes()
        opt = unpack_from("<I", data, 60)[0] + 24
        pc = unpack_from("<I", data, opt + 292)[0] + offset

        def changed(raw, address):
            # Change just the file premise.
            # The PE, decoded operand and projected target remain unchanged.
            return raw[address] ^ int(address == pc)

        capture = partial(subprocess.run, capture_output=True, timeout=300)
        with (
            patch("frame_fetch.file_byte", changed),
            patch("check_mapping.subprocess.run", capture),
            self.assertRaises(subprocess.CalledProcessError) as raised,
        ):
            check(
                Path(os.environ["RETURN_ANTT"]).resolve(),
                [image],
                heap=Path(os.environ["RETURN_BLOBS"]),
                baseline_return=True,
            )
        log = raised.exception.stdout + raised.exception.stderr
        self.assertEqual(raised.exception.returncode, 1, log)
        if trap:
            # One mismatch per branch, in its own memory snapshot.
            expected = f"TypeMismatch: expected type `file {pc} ≡ 11`".encode()
            self.assertEqual(log.count(expected), 2, log)
            self.assertEqual(log.count(b"(in `frameFetch0`)"), 2, log)
        else:
            self.assertIn(b"TypeMismatch: in `frameFetch0`", log)
        self.assertIn(b"was not checked: exitRequest0", log)
        self.assertIn(b"2 rejected, 0 with holes", log)

    def test_baseline_result(self):
        image = Path(os.environ["RETURN_IMAGE"]).with_name("baseline.exe")
        data = image.read_bytes()
        opt = unpack_from("<I", data, 60)[0] + 24
        text = unpack_from("<I", data, opt + 292)[0]
        get, main = text + 16, text + 96
        targets = "TacticRefused: in `baselineTargets0`"
        cases = (
            ("immediate", get + 27, "TypeMismatch: in `baselineValue0`"),
            ("get target", main + 27, targets),
            ("outer guard", main + 19, targets),
            ("inner guard", get + 19, targets),
            ("stack size", get + 13, "ValueError: unexpected Baseline prologue"),
            ("spill", main + 37, "ValueError: unexpected Baseline epilogue"),
            (
                "zero extension",
                main + 32,
                "ValueError: unexpected Baseline call or conversion",
            ),
            ("trap", text + 2336, "ValueError: unexpected stack trap"),
        )
        self.replay(image, "--baseline-return", cases)

    def replay(self, image, mode, cases):
        data = image.read_bytes()
        antt = Path(os.environ["RETURN_ANTT"]).resolve()
        blobs = Path(os.environ["RETURN_BLOBS"])
        command = [
            sys.executable,
            "-B",
            str(Path(__file__).with_name("check_mapping.py")),
            "--antt",
            antt,
            "--heap",
            blobs,
            mode,
        ]
        subprocess.run([*command, image], check=True, timeout=300)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "changed.bin"
            for name, offset, diagnostic in cases:
                with self.subTest(name=name):
                    changed = bytearray(data)
                    changed[offset] ^= 1
                    path.write_bytes(changed)
                    result = subprocess.run(
                        [*command, path], check=False, capture_output=True, timeout=300
                    )
                    log = result.stdout + result.stderr
                    self.assertEqual(result.returncode, 1, log)
                    self.assertIn(diagnostic.encode(), log)
                    if name in ("result", "main"):
                        kind = "TypeMismatch" if name == "result" else "TacticRefused"
                        self.assertIn(f"{kind}: in `leafExecution0`".encode(), log)
                        self.assertIn(
                            b"were not checked: leafFetch0, exitRequest0 (via leafFetch0)",
                            log,
                        )
                        self.assertIn(b"4 rejected, 0 with holes", log)
                    elif name in ("mov opcode", "ret opcode"):
                        expected = 184 if name == "mov opcode" else 195
                        self.assertIn(f"file {offset} ≡ {expected}".encode(), log)
                        self.assertIn(b"(in `leafFetch0`)", log)
                        self.assertIn(b"was not checked: exitRequest0", log)
                        self.assertIn(b"3 rejected, 0 with holes", log)
                    elif name == "get target":
                        self.assertIn(b"in `frameControl0`", log)
                        self.assertIn(b"was not checked: exitRequest0", log)
                        self.assertIn(b"in `frameFetch0`", log)
                        self.assertIn(b"4 rejected, 0 with holes", log)
                    elif name in ("outer guard", "inner guard"):
                        lemma = (
                            "outerTaken0" if name == "outer guard" else "innerTaken0"
                        )
                        self.assertIn(f"in `{lemma}`".encode(), log)
                        self.assertIn(b"in `frameFetch0`", log)
                        self.assertIn(b"was not checked: exitRequest0", log)
                        self.assertIn(b"4 rejected, 0 with holes", log)
                    elif name == "immediate":
                        self.assertIn(b"was not checked: exitRequest0", log)
                        self.assertIn(b"2 rejected, 0 with holes", log)
                    elif not diagnostic.startswith("ValueError"):
                        self.assertIn(b"1 rejected, 0 with holes", log)


class StackModel(unittest.TestCase):
    def test_changed_semantics(self):
        from unittest.mock import patch

        import leaf_step

        with TemporaryDirectory() as directory:
            temp = Path(directory)
            (temp / "specs").mkdir()
            for file in ("Loaded.antt", "Machine.antt"):
                rel = "specs/" + file
                original = (leaf_step.ASSEMBLER / rel).read_bytes()
                (temp / rel).write_bytes(b"\n" + original)
                with (
                    patch.object(leaf_step, "ASSEMBLER", temp),
                    self.assertRaisesRegex(ValueError, file),
                ):
                    leaf_step.leaf_source()
                (temp / rel).write_bytes(original)

    def test_changed_assembler(self):
        from unittest.mock import patch

        import stack_memory

        with TemporaryDirectory() as directory:
            temp = Path(directory)
            for rel in ("specs/Machine.antt", "lemmas/Bytes.antt"):
                path = temp / rel
                path.parent.mkdir()
                original = (stack_memory.ASSEMBLER / rel).read_bytes()
                path.write_bytes(b"\n" + original)
                with (
                    patch.object(stack_memory, "ASSEMBLER", temp),
                    self.assertRaisesRegex(ValueError, rel),
                ):
                    stack_memory.stack_source()
                path.write_bytes(original)

    @unittest.skipUnless(os.getenv("RETURN_ANTT"), "requires AnTT")
    def test_overlapping_spill(self):
        # Alias both the spill and its reload with main's saved RBP.
        self.reject_stack_change("(s - 32)", "(s - 8)", 6, b"stack_roundtrip")

    @unittest.skipUnless(os.getenv("RETURN_ANTT"), "requires AnTT")
    def test_import_overlaps_caller(self):
        # Permit a one-byte overlap with the outer return address.
        for start, lemma in (
            ("p + 8 ≤ s - 184", b"stack_keeps"),
            ("p < s - 184", b"stack_byte"),
        ):
            with self.subTest(lemma=lemma):
                self.reject_stack_change(
                    f"({start}) ⊎ (s + 8 ≤ p)", f"({start}) ⊎ (s + 7 ≤ p)", 1, lemma
                )

    @unittest.skipUnless(os.getenv("RETURN_ANTT"), "requires AnTT")
    def test_unsigned_stack_guard(self):
        # A wrapped negative candidate compares above the limit as unsigned.
        self.reject_stack_change(
            "ltb (flip_sign (wrap (s + (2 ^ 64 - depth)))) (flip_sign limit)",
            "ltb (wrap (s + (2 ^ 64 - depth))) limit",
            1,
            b"guard_trap",
        )

    @unittest.skipUnless(os.getenv("RETURN_ANTT"), "requires AnTT")
    def test_exit_call_push(self):
        for old, new in (
            ("stored 8 entry (pc + 7)", "stored 8 entry (pc + 6)"),
            ("(slot + 8 ≤ sp - 8)", "(slot + 8 ≤ sp - 7)"),
            ("sp % 16 ≡ 0", "sp % 16 ≡ 8"),
        ):
            with self.subTest(old=old):
                self.reject_stack_change(old, new, 1, b"exit_push")

    def reject_stack_change(self, old, new, count, lemma):
        from check_mapping import HERE, PROJECT
        from stack_memory import stack_source

        source = stack_source()
        self.assertEqual(source.count(old), count)
        with TemporaryDirectory(dir=HERE) as directory:
            root = Path(directory)
            (root / "antt-project.json").write_bytes(
                (PROJECT / "antt-project.json").read_bytes()
            )
            src = root / "src"
            src.mkdir()
            (src / "Lib.antt").write_text(
                source.replace(old, new), encoding="utf-8", newline="\n"
            )
            run = subprocess.run(
                [
                    Path(os.environ["RETURN_ANTT"]).resolve(),
                    "check",
                    "--no-cache",
                    "-j",
                    "4",
                    src,
                ],
                capture_output=True,
                check=False,
                timeout=300,
            )
            log = run.stdout + run.stderr
            self.assertEqual(run.returncode, 1, log)
            self.assertIn(b"in `" + lemma + b"`", log)
            self.assertIn(b"1 rejected, 0 with holes", log)


class ExitReplay(unittest.TestCase):
    def test_identity_and_dword(self):
        import hashlib

        from winuser_exit import observation

        digest = hashlib.sha256(b"image").digest()
        with self.assertRaisesRegex(ValueError, "different image"):
            observation(b"modified", (digest, 3))
        for status in (-1, 2**32, True, "3"):
            with self.assertRaisesRegex(ValueError, "DWORD"):
                observation(b"image", (digest, status))
        for status in (0, 3, 2**32 - 1):
            self.assertEqual(observation(b"image", (digest, status)), status)

    @unittest.skipUnless(
        all(
            os.getenv(name)
            for name in (
                "WINUSER_REPOSITORY",
                "RETURN_ANTT",
                "RETURN_IMAGE",
                "RETURN_BLOBS",
            )
        ),
        "requires pinned WinUser checkout and linked return fixture",
    )
    def test_wrong_observed_exit(self):
        import hashlib
        from unittest.mock import patch

        from check_mapping import check

        image = Path(os.environ["RETURN_IMAGE"])
        digest = hashlib.sha256(image.read_bytes()).digest()
        repository = Path(os.environ["WINUSER_REPOSITORY"])
        original = subprocess.run

        def capture(command, **kwargs):
            if command[1] == "check":
                kwargs.update(capture_output=True, timeout=300)
            return original(command, **kwargs)

        with (
            patch("check_mapping.subprocess.run", capture),
            self.assertRaises(subprocess.CalledProcessError) as raised,
        ):
            check(
                Path(os.environ["RETURN_ANTT"]).resolve(),
                [image],
                heap=Path(os.environ["RETURN_BLOBS"]),
                return_sample=True,
                winuser_exit=(repository, {image: (digest, 2)}),
            )
        log = raised.exception.stdout + raised.exception.stderr
        self.assertEqual(raised.exception.returncode, 1, log)
        self.assertIn(b"TypeMismatch: in `exitRequest0`", log)
        self.assertIn(b"1 rejected, 0 with holes", log)


class ContractInputs(unittest.TestCase):
    def test_change_before_handoff(self):
        from unittest.mock import Mock, patch

        from prover import test_contracts

        for name in ("sample.rt", "spec.antt"):
            with self.subTest(name=name), TemporaryDirectory() as directory:
                work = Path(directory)
                consume = Mock()

                def change(command, *, check, target=work / name):
                    self.assertTrue(check)
                    Path(command[command.index("--output") + 1]).write_bytes(b"output")
                    if command[1] == "theorem":
                        target.write_bytes(b"changed")

                with (
                    patch("prover.subprocess.run", change),
                    self.assertRaisesRegex(ValueError, "changed during contract"),
                ):
                    test_contracts(Path("compiler"), work, [], on_checked=consume)
                consume.assert_not_called()
