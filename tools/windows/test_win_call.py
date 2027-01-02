# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Exercise the pinned model loader and mutate WinCall premises."""

import os
import shutil
import subprocess
import unittest
from functools import partial
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

import check_mapping
import win_call


class WinCallTests(unittest.TestCase):
    def test_fixture_required(self):
        with self.assertRaisesRegex(ValueError, "requires return fixtures"):
            check_mapping.check(None, [], win_call=Path("."))

    def test_model_digest(self):
        with (
            TemporaryDirectory() as temp,
            self.assertRaisesRegex(ValueError, "Foundation inputs"),
        ):
            win_call.mount(Path(temp) / "missing", Path(temp))

    def test_text_links(self):
        with TemporaryDirectory(dir=Path.cwd()) as temp:
            root = Path(temp).relative_to(Path.cwd())
            source = root / "x86/antt"
            source.mkdir(parents=True)
            for name in ("xed", "lean4"):
                target = root / "third_party" / name / "file.antt"
                target.parent.mkdir(parents=True)
                target.write_bytes(b"sample\r\n")
                (source / (name + ".antt")).write_bytes(
                    f"../../third_party/{name}/file.antt".encode()
                )
            win_call.materialize(source, root / "out")
            for name in ("xed", "lean4"):
                self.assertEqual(
                    (root / "out" / (name + ".antt")).read_bytes(), b"sample\n"
                )
            (source / "other.antt").write_bytes(b"../../other")
            with self.assertRaises(ValueError):
                win_call.materialize(source, root / "out")

    def reject(self, old, new, claim=b"`bind`", error_kind=b"TypeMismatch"):
        mount = win_call.mount

        def altered(foundation, root):
            imports = mount(foundation, root)
            file = root / "src/ExitBridge.antt"
            source = file.read_text(encoding="utf-8")
            self.assertEqual(source.count(old), 1)
            file.write_text(source.replace(old, new), encoding="utf-8", newline="\n")
            return imports

        self.reject_model(
            patch("win_call.mount", altered), b"ExitBridge.antt:", claim, error_kind
        )

    def reject_model(self, mutation, module, claim, error_kind=b"TypeMismatch"):
        if not os.environ.get("WINCALL_FOUNDATION"):
            self.skipTest("requires WinCall and the linked Dev fixture")
        capture = partial(subprocess.run, capture_output=True, timeout=300)
        with (
            mutation,
            patch("check_mapping.subprocess.run", capture),
            self.assertRaises(subprocess.CalledProcessError) as error,
        ):
            check_mapping.check(
                Path(os.environ["RETURN_ANTT"]).resolve(),
                [Path(os.environ["RETURN_IMAGE"])],
                heap=Path(os.environ["RETURN_BLOBS"]),
                return_sample=True,
                win_call=Path(os.environ["WINCALL_FOUNDATION"]),
            )
        output = error.exception.stdout + error.exception.stderr
        self.assertIn(module, output)
        self.assertIn(error_kind, output)
        self.assertIn(claim, output)

    def test_write_resume_pc(self):
        self.reject(
            "toNat y.user.rip ≡ back", "toNat y.user.rip ≡ back + 1", b"`writeResume`"
        )

    def test_write_resume_count(self):
        self.reject(
            "find 3 reply.outputs ≡ some out",
            "find 2 reply.outputs ≡ some out",
            b"`writeResume`",
            b"RewriteNoOccurrence",
        )

    def test_write_resume_width(self):
        self.reject(
            "y.user Gpr.rax % 4294967296", "y.user Gpr.rax % 65536", b"`writeResume`"
        )

    def test_failure_exit_slot(self):
        self.reject(
            "P.imports 0 ≡ some Api.ExitProcess",
            "P.imports 1 ≡ some Api.ExitProcess",
            b"`failureExit`",
        )

    def test_failure_exit_code(self):
        self.reject(
            "status ≡ 1 → FailureExit", "status ≡ 2 → FailureExit", b"`failureExit`"
        )

    def test_write_slot(self):
        self.reject("P.imports 11", "P.imports 10", b"`writeBind`")

    def test_write_fifth(self):
        self.reject(
            "x.memory) pushed (sp + 32) 8",
            "x.memory) pushed (sp + 40) 8",
            b"`writeBind`",
        )

    def test_write_message(self):
        self.reject("Gpr.rdx ≡ msg", "Gpr.rdx ≡ msg + 1", b"`writeBind`")

    def test_wrong_slot(self):
        self.reject("table + 8 * 54", "table + 8 * 53")

    def test_wrong_code(self):
        self.reject("rdx % 4294967296 ≡ code", "rdx % 4294967296 ≡ code + 1")

    def test_wrong_return(self):
        self.reject(
            "returnAddress P t x ≡ back)\n\npub bind",
            "returnAddress P t x ≡ back + 1)\n\npub bind",
        )

    def test_writable_code(self):
        from win_load import projection

        def changed(data, index, slots):
            model = projection(data, index, slots)
            self.assertIn("flags = 1610612768", model)
            return model.replace("flags = 1610612768", "flags = 3758096416")

        self.reject_model(
            patch("win_load.projection", changed), b"Lib.antt:", b"`loadProfile0`"
        )

    def test_redirected_target(self):
        from win_load import application

        def changed(*args):
            model = application(*args)
            self.assertEqual(model.count("p.target loadedExit0"), 1)
            return model.replace("p.target loadedExit0", "p.target loadedExit0 + 1")

        self.reject_model(
            patch("win_load.application", changed), b"Lib.antt:", b"`loadedRequest0`"
        )

    def reject_fragment(self, name, old, new, claim, kind=b"TacticRefused"):
        with TemporaryDirectory() as temp:
            project = Path(temp) / "mapping"
            shutil.copytree(check_mapping.PROJECT, project)
            path = project / name
            source = path.read_text(encoding="utf-8")
            self.assertIn(old, source)
            path.write_text(source.replace(old, new), encoding="utf-8")
            self.reject_model(
                patch("check_mapping.PROJECT", project),
                b"Lib.antt:",
                claim,
                kind,
            )

    def test_short_entry_stack(self):
        self.reject_fragment(
            "Startup.antt", "215 ≤ room", "214 ≤ room", b"`startFrame`"
        )

    def test_store_above_stack(self):
        self.reject_fragment(
            "Startup.antt", "top - 64 + 24", "top - 64 + 64", b"`startKeeps`"
        )

    def reject_argument_byte(self, offset, claim):
        from argument_layout import argument_claims

        def changed(data, index, slots):
            altered = bytearray(data)
            entry = int.from_bytes(data[104:108], "little")
            altered[entry + offset] ^= 1
            return argument_claims(altered, index, slots)

        self.reject_model(
            patch("argument_layout.argument_claims", changed), b"Lib.antt:", claim
        )

    def test_string_rounding(self):
        self.reject_argument_byte(1049, b"`argBytes0_1042`")

    def test_pointer_rounding(self):
        self.reject_argument_byte(1087, b"`argBytes0_1071`")

    def test_encoding_width(self):
        self.reject_argument_byte(1433, b"`argBytes0_1414`")

    def test_encoding_capacity(self):
        self.reject_argument_byte(1468, b"`argBytes0_1414`")

    def test_extra_path_call(self):
        self.reject_argument_byte(516, b"`argBytes0_387`")

    def test_env_measure_call(self):
        self.reject_argument_byte(1017, b"`argBytes0_946`")

    def test_missing_path_budget(self):
        self.reject_fragment(
            "Vector.antt",
            "argCountPath (s ∷ _) = argMeasure s",
            "argCountPath (s ∷ _) = 0",
            b"`argBudgetBound`",
        )

    def test_utf16_lookahead(self):
        self.reject_fragment(
            "Utf16.antt",
            "(pos + 4 ≤ end)",
            "(pos + 6 ≤ end)",
            b"`argDecodeReads`",
        )

    def test_utf16_skip_unit(self):
        self.reject_fragment(
            "Utf16.antt",
            "argSingle a ∷ one",
            "argSingle a ∷ two",
            b"`argDecodeEdges`",
            b"TypeMismatch",
        )

    def test_payload_mask(self):
        self.reject_fragment(
            "Payload.antt",
            "argLast n = 128 + n % 64",
            "argLast n = 128 + n % 32",
            b"`argTrailEq`",
            b"TypeMismatch",
        )

    def test_payload_index(self):
        self.reject_fragment(
            "Payload.antt",
            "get_or (argEmit c (argWidth c)) i 0",
            "get_or (argEmit c (argWidth c)) (i + 1) 0",
            b"`argStringCorrect`",
            b"TypeMismatch",
        )

    def test_payload_prefix(self):
        self.reject_argument_byte(1536, b"`argBytes0_1470`")

    def test_shifted_string_pointer(self):
        self.reject_fragment(
            "Vector.antt",
            "little dst",
            "little (dst + 1)",
            b"`argBatchContents`",
            b"TypeMismatch",
        )

    def test_wrong_argc(self):
        self.reject_fragment(
            "Vector.antt",
            "little (argEntries args)",
            "little (argEntries args + 1)",
            b"`argFillCorrect`",
            b"TypeMismatch",
        )

    def test_nonzero_auxiliary_value(self):
        self.reject_fragment(
            "Vector.antt",
            "(tail + 16) (little 0)",
            "(tail + 16) (little 1)",
            b"`argFillCorrect`",
            b"TypeMismatch",
        )

    def reject_store(self, offset, value, claim):
        from argument_layout import table_claims

        def changed(data, index, entry):
            altered = bytearray(data)
            self.assertNotEqual(altered[entry + offset], value)
            altered[entry + offset] = value
            return table_claims(altered, index, entry)

        self.reject_model(
            patch("argument_layout.table_claims", changed), b"Lib.antt:", claim
        )

    def test_store_source(self):
        # A MOV from RBP must not be accepted as a store from RAX.
        self.reject_store(394, 0x2F, b"`argStore0_392Decode`")

    def test_store_separator(self):
        self.reject_store(428, 1, b"`argStore0_425Decode`")

    def test_store_displacement(self):
        self.reject_store(494, 8, b"`argStore0_491Decode`")

    def test_tail_fetch_overlap(self):
        # Allow the destination to overwrite the last byte of the third MOV.
        self.reject_fragment(
            "StoreBridge.antt",
            "pc + 11 ≤ s.register StoreDi",
            "pc + 10 ≤ s.register StoreDi",
            b"`tailRun`",
        )

    def test_tail_wrap(self):
        self.reject_fragment(
            "StoreBridge.antt",
            "s.register StoreDi + 24 ≤ 2 ^ 64",
            "s.register StoreDi + 23 ≤ 2 ^ 64",
            b"`tailRun`",
        )

    def test_tail_xor_source(self):
        # XOR EAX, ECX does not establish zero for all initial registers.
        self.reject_store(483, 0xC8, b"`argClear0Decode`")

    def test_tail_xor_opcode(self):
        # OR EAX, EAX preserves the low 32 bits instead of clearing it.
        self.reject_store(482, 0x09, b"`argClear0Decode`")

    def test_tail_cursor_stride(self):
        self.reject_fragment(
            "StoreBridge.antt",
            "argCursor rest (ptr + 8)",
            "argCursor rest (ptr + 7)",
            b"`argCursorEnd`",
        )

    def test_tail_permission_gap(self):
        # A writable region ending before the table cannot cover its stores.
        self.reject_fragment(
            "StoreBridge.antt",
            "q < base + argTotal n size → writable",
            "q < base + 65011712 → writable",
            b"`argTailRoom`",
        )

    def test_count_advance_destination(self):
        # ADD RSI,8 leaves the pointer cursor unchanged.
        self.reject_store(397, 0xC6, b"`argAdvance0_392Decode`")

    def test_separator_advance_width(self):
        # Dropping REX.W changes the operation to a 32-bit add.
        self.reject_store(432, 0x40, b"`argAdvance0_425Decode`")

    def test_convert_advance_stride(self):
        self.reject_store(576, 7, b"`argAdvance0_570Decode`")

    def test_advance_wrap(self):
        # The store fits at 2^64 - 8, but the one-past pointer wraps.
        self.reject_fragment(
            "StoreBridge.antt",
            "ptr + 8 * argEntries items < 2 ^ 64",
            "ptr + 8 * argEntries items ≤ 2 ^ 64",
            b"`walkEnd`",
        )

    def test_convert_branch(self):
        # Reverse JZ to JNZ at entry + 593.
        self.reject_store(593, 0x75, b"`argConvert0Code`")

    def test_convert_stack_discard(self):
        self.reject_store(602, 16, b"`argConvert0Code`")

    def test_convert_failure_target(self):
        self.reject_store(604, 0x4F, b"`argConvert0Code`")

    def test_convert_zero_count(self):
        # Treating every return as zero would discard successful conversions.
        self.reject_fragment(
            "StoreBridge.antt",
            "convertCount cs dst limit = argAdvance cs dst limit - dst",
            "convertCount cs dst limit = 0",
            b"`convertRun`",
        )

    def test_encode_missing_terminator_count(self):
        self.reject_fragment(
            "EncodeLoop.antt",
            "(encodeWrap (acc + 1), argPut",
            "(encodeWrap (acc + 1) - 1, argPut",
            b"`encodeFits`",
            b"TypeMismatch",
        )

    def test_encode_partial_count(self):
        self.reject_fragment(
            "EncodeLoop.antt",
            "argPut mem dst 1 (λ _. 0)) (0, mem)",
            "argPut mem dst 1 (λ _. 0)) (acc, mem)",
            b"`encodeShort`",
            b"TypeMismatch",
        )

    def test_encode_saved_overlap(self):
        self.reject_fragment(
            "EncodeLoop.antt",
            "s.register StoreSp + 8 ≤ s.register Store13",
            "s.register StoreSp + 7 ≤ s.register Store13",
            b"`encodeSaved`",
        )

    def reject_width(self, offset, value):
        from argument_layout import width_claim

        def changed(data, index, entry):
            altered = bytearray(data)
            self.assertNotEqual(altered[entry + offset], value)
            altered[entry + offset] = value
            return width_claim(altered, index, entry)

        self.reject_model(
            patch("argument_layout.width_claim", changed),
            b"Lib.antt:",
            b"`argWidth0Code`",
        )

    def test_width_branch(self):
        self.reject_width(1427, 24)

    def test_width_threshold(self):
        self.reject_width(1433, 1)

    def test_width_add_size(self):
        # Clear REX.W, changing the accumulator from RAX to EAX.
        self.reject_width(1453, 0x44)

    def test_width_join(self):
        self.reject_fragment(
            "WidthStep.antt",
            "(14 + byte 13, a)",
            "(14 + byte 13 + 1, a)",
            b"`widthJoin`",
            b"TypeMismatch",
        )

    def test_width_count_skip(self):
        self.reject_width(1460, 59)

    def test_width_capacity_inclusive(self):
        # JAE would reject an exact fit. JA accepts it.
        self.reject_width(1468, 0x73)

    def test_width_capacity_target(self):
        self.reject_width(1469, 61)

    def test_width_count_target(self):
        self.reject_fragment(
            "WidthStep.antt",
            "(47 + get_or code 46 0)",
            "(48 + get_or code 46 0)",
            b"`widthCountOnly`",
            b"TypeMismatch",
        )

    def reject_end(self, offset, value, claim=b"`argEnd0Code`"):
        from argument_layout import end_claim

        def changed(data, index, entry):
            altered = bytearray(data)
            self.assertNotEqual(altered[entry + offset], value)
            altered[entry + offset] = value
            return end_claim(altered, index, entry)

        self.reject_model(
            patch("argument_layout.end_claim", changed),
            b"Lib.antt:",
            claim,
        )

    def test_encoder_back_edge(self):
        self.reject_end(1525, 0x4B)

    def test_encoder_return(self):
        self.reject_end(1529, 0x90)

    def test_encoder_clear(self):
        self.reject_end(1530, 0x09)

    def test_encoder_negative_displacement(self):
        self.reject_fragment(
            "WidthStep.antt",
            "(1529 + disp - 2 ^ 32)",
            "(1529 + disp - 2 ^ 31)",
            b"`encodeNextPoint`",
            b"TypeMismatch",
        )

    def test_encoder_failure_return(self):
        self.reject_end(1532, 0x90)

    def test_encoder_outer_overlap(self):
        self.reject_fragment(
            "ScratchLoop.antt",
            "s.register StoreSp + 16 ≤ s.register Store13",
            "s.register StoreSp + 15 ≤ s.register Store13",
            b"`encodeToCaller`",
        )

    def test_encoder_saved_target(self):
        self.reject_fragment(
            "ScratchLoop.antt",
            "s.bytes ≡ entry + 590",
            "s.bytes ≡ entry + 591",
            b"`encodeToCaller`",
            b"TypeMismatch",
        )

    def test_encoder_call_opcode(self):
        self.reject_end(585, 0xE9, b"`argCall0Code`")

    def test_encoder_call_displacement(self):
        self.reject_end(586, 0xF4, b"`argCall0Code`")

    def test_encoder_push_underflow(self):
        self.reject_fragment(
            "WidthStep.antt",
            "8 ≤ prior.register StoreSp",
            "7 ≤ prior.register StoreSp",
            b"`encodePush`",
            b"TypeMismatch",
        )

    def reject_scratch(self, offset, value):
        from argument_layout import scratch_claim

        def changed(data, index, entry):
            altered = bytearray(data)
            self.assertNotEqual(altered[entry + offset], value)
            altered[entry + offset] = value
            return scratch_claim(altered, index, entry)

        self.reject_model(
            patch("argument_layout.scratch_claim", changed),
            b"Lib.antt:",
            b"`argScratch0Code`",
        )

    def test_scratch_push(self):
        self.reject_scratch(1471, 0x53)

    def test_scratch_pop(self):
        self.reject_scratch(1502, 0x5B)

    def test_scratch_store(self):
        self.reject_scratch(1495, 0x18)

    def test_scratch_mark(self):
        self.reject_scratch(1536, 0xE0)

    def test_scratch_overlap(self):
        self.reject_fragment(
            "EncoderScratch.antt",
            "dst + width ≤ sp - 8",
            "dst + width ≤ sp - 7",
            b"`scratchRestore`",
        )

    def test_scratch_loop_prefix(self):
        self.reject_fragment(
            "ScratchLoop.antt",
            "scratchLoop cs sp next limit total written",
            "scratchLoop cs sp next limit total mem",
            b"`scratchRefines`",
            b"TypeMismatch",
        )

    def test_scratch_loop_slot(self):
        self.reject_fragment(
            "ScratchLoop.antt",
            "(limit ≤ s.register StoreSp - 8)",
            "(limit ≤ s.register StoreSp - 7)",
            b"`scratchOutside`",
            b"TypeMismatch",
        )

    def test_bits_mask(self):
        self.reject_scratch(1487, 0x1F)

    def test_bits_shift(self):
        self.reject_scratch(1498, 5)

    def test_bits_table(self):
        self.reject_scratch(1506, 22)

    def test_bits_stride(self):
        self.reject_fragment(
            "EncoderBits.antt",
            "40 + disp - 12 + width - 1",
            "40 + disp - 12 + width",
            b"`bitsMatch`",
            b"TypeMismatch",
        )

    def reject_reader(self, offset, value, claim=b"`argReader0Code`"):
        from argument_layout import reader_claim

        def changed(data, index, entry):
            altered = bytearray(data)
            self.assertNotEqual(altered[entry + offset], value)
            altered[entry + offset] = value
            return reader_claim(altered, index, entry)

        self.reject_model(
            patch("argument_layout.reader_claim", changed),
            b"Lib.antt:",
            claim,
        )

    def test_reader_mask(self):
        self.reject_reader(1361, 0xF8)

    def test_reader_low_range(self):
        self.reject_reader(1387, 0xFE)

    def test_reader_pair_advance(self):
        self.reject_reader(1413, 4)

    def test_reader_skip(self):
        self.reject_reader(1392, 20)

    def test_reader_input_overlap(self):
        self.reject_fragment(
            "LiveReader.antt",
            "(end ≤ dst) ⊎ (limit ≤ pos)",
            "(end ≤ dst + 1) ⊎ (limit ≤ pos)",
            b"`liveRun`",
        )

    def test_reader_stack_overlap(self):
        self.reject_fragment(
            "LiveReader.antt",
            "(end ≤ sp - 8) ⊎ (sp ≤ pos)",
            "(end ≤ sp - 7) ⊎ (sp ≤ pos)",
            b"`liveRun`",
        )

    def test_reader_failure_prefix(self):
        self.reject_fragment(
            "LiveReader.antt",
            "≡ (0, mem)",
            "≡ (0, λ _. 0)",
            b"`liveRun`",
            b"TypeMismatch",
        )

    def reject_reader_overlap(
        self, old, new, kind=b"TacticRefused", claim=b"`argReader0`"
    ):
        from argument_layout import reader_claim

        def changed(data, index, entry):
            original = reader_claim(data, index, entry)
            altered = original.replace(old, new)
            self.assertNotEqual(original, altered)
            return altered

        self.reject_model(
            patch("argument_layout.reader_claim", changed),
            b"Lib.antt:",
            claim,
            kind,
        )

    def test_reader_call_overlap(self):
        self.reject_reader_overlap(
            "prior.register StoreSp ≤ span.start",
            "prior.register StoreSp - 1 ≤ span.start",
        )

    def test_input_env_overlap(self):
        self.reject_reader_overlap(
            "caller.register StoreSp + 104 ≤ p.base",
            "caller.register StoreSp + 103 ≤ p.base",
        )

    def test_input_call_overlap(self):
        self.reject_reader_overlap(
            ")).register StoreSp ≤ p.base",
            ")).register StoreSp - 1 ≤ p.base",
        )

    def test_input_table_overlap(self):
        self.reject_reader_overlap(
            ")).register StoreDi + 8 ≤ p.base",
            ")).register StoreDi + 7 ≤ p.base",
        )

    def test_input_limit_overlap(self):
        self.reject_reader_overlap(
            ")).register StoreDi + 8 ≤ caller.register StoreSp + 88",
            ")).register StoreDi + 7 ≤ caller.register StoreSp + 88",
        )

    def test_input_limit_origin(self):
        self.reject_reader_overlap(
            "readWord 8 (caller.register StoreSp + 88) caller.bytes",
            "readWord 8 (caller.register StoreSp + 96) caller.bytes",
            b"TypeMismatch",
        )

    def test_count_null_branch(self):
        self.reject_reader(317, 0x6E, b"`argCount0Code`")

    def test_count_scan_branch(self):
        self.reject_reader(340, 0xF6, b"`argCount0Code`")

    def test_count_slot(self):
        self.reject_reader(347, 72, b"`argCount0Code`")

    def test_count_jump(self):
        self.reject_reader(349, 0x50, b"`argCount0Jump`")

    def test_count_double_increment(self):
        self.reject_fragment(
            "EnvCount.antt",
            "encodeWrap (n + 1)",
            "encodeWrap (n + 2)",
            b"`envCountRun`",
        )

    def test_count_handoff_short(self):
        self.reject_fragment(
            "EnvCount.antt",
            "later.bytes (sp + 72) (sp + 88)",
            "later.bytes (sp + 72) (sp + 87)",
            b"`envTransfer`",
            b"TypeMismatch",
        )

    def reject_measure_byte(self, offset, value, claim):
        from argument_layout import measure_claim

        def changed(data, index, entry):
            altered = bytearray(data)
            self.assertNotEqual(altered[entry + offset], value)
            altered[entry + offset] = value
            return measure_claim(altered, index, entry)

        self.reject_model(
            patch("argument_layout.measure_claim", changed), b"Lib.antt:", claim
        )

    def reject_growth_byte(self, offset, value, claim, target="grow_claim"):
        import argument_layout

        original = getattr(argument_layout, target)

        def changed(data, index, entry):
            altered = bytearray(data)
            self.assertNotEqual(altered[entry + offset], value)
            altered[entry + offset] = value
            return original(altered, index, entry)

        self.reject_model(
            patch.object(argument_layout, target, changed), b"Lib.antt:", claim
        )

    def test_failure_invalid_target(self):
        self.reject_growth_byte(1222, 0xDF, b"`argFailure0_1207`", "failure_claim")

    def test_failure_overlapped(self):
        self.reject_growth_byte(1251, 40, b"`argFailure0_1226`", "failure_claim")

    def test_failure_text(self):
        self.reject_growth_byte(1329, 10, b"`argFailure0_1265`", "failure_claim")

    def test_failure_exit(self):
        self.reject_growth_byte(937, 0, b"`argFailure0_936`", "failure_claim")

    def test_grow_new_origin(self):
        self.reject_growth_byte(1176, 1, b"`argGrow0_1169`")

    def test_grow_limit_displacement(self):
        self.reject_growth_byte(1185, 0xBD, b"`argGrow0_1169`")

    def test_grow_limit_slot(self):
        self.reject_growth_byte(1192, 80, b"`argGrow0_1169`")

    def test_grow_resume_target(self):
        self.reject_growth_byte(1194, 0xB4, b"`argGrow0_1193`")

    def test_grow_release_slot(self):
        self.reject_growth_byte(1138, 8, b"`argGrow0_1116`")

    def test_grow_alloc_flags(self):
        self.reject_growth_byte(1151, 16, b"`argGrow0_1143`")

    def test_grow_null_target(self):
        self.reject_growth_byte(1168, 28, b"`argGrow0_1164`")

    def test_diagnostic_replay_length(self):
        self.reject_fragment(
            "Grow.antt",
            "\n    failText (growImmediate failSetup 12) result used",
            "\n    failText 65 result used",
            b"`diagnosticExamples`",
            b"TypeMismatch",
        )

    def test_diagnostic_replay_handle(self):
        self.reject_fragment(
            "Grow.antt",
            "diagnosticAllowed (growImmediate failRequest 1) h (eqb (failTarget h) 1226)",
            "diagnosticAllowed (growImmediate failRequest 1) h (not (eqb h 0))",
            b"`diagnosticExamples`",
            b"TypeMismatch",
        )

    def test_growth_trace_success(self):
        self.reject_fragment(
            "Grow.antt",
            "cond (eqb (growNext reply new) 1198)",
            "cond true",
            b"`growthExitExamples`",
            b"TypeMismatch",
        )

    def test_growth_trace_release(self):
        self.reject_fragment(
            "Grow.antt",
            "failedGrowth stack_size 65536 target",
            "failedGrowth stack_size 65536 65536",
            b"`growthExitExamples`",
            b"TypeMismatch",
        )

    def test_grow_free_width(self):
        self.reject_fragment(
            "Grow.antt",
            "not (eqb (result % 2 ^ 32) 0)",
            "not (eqb result 0)",
            b"`growExamples`",
            b"TypeMismatch",
        )

    def reject_size_byte(self, offset, value):
        from argument_layout import size_claim

        def changed(data, index, entry):
            altered = bytearray(data)
            self.assertNotEqual(altered[entry + offset], value)
            altered[entry + offset] = value
            return size_claim(altered, index, entry)

        self.reject_model(
            patch("argument_layout.size_claim", changed),
            b"Lib.antt:",
            b"`argSize0Code`",
        )

    def test_size_bias(self):
        self.reject_size_byte(1049, 254)

    def test_size_pointer_rounding(self):
        self.reject_size_byte(1087, 54)

    def test_size_reuse_target(self):
        self.reject_size_byte(1112, 6)

    def test_size_wrong_guard(self):
        self.reject_fragment(
            "MeasureSize.antt",
            "leb strings (readWord 4 64 byte)",
            "leb ptrs (readWord 4 64 byte)",
            b"`sizeTargetRun`",
            b"TypeMismatch",
        )

    def test_argv_stride(self):
        self.reject_fragment(
            "MeasureArgv.antt",
            "let slot = table + i * 8 in\n  let after",
            "let slot = table + i * 4 in\n  let after",
            b"`argvVisitsRun`",
            b"TypeMismatch",
        )

    def test_argv_empty_path(self):
        self.reject_fragment(
            "MeasureArgv.antt",
            "(988 + 8) 988",
            "(988 + 7) 988",
            b"`argvPathRun`",
            b"TypeMismatch",
        )

    def test_argv_second_path(self):
        self.reject_fragment(
            "MeasureArgv.antt",
            "× argvRead base s measurePath entry sp table mem",
            "× argvRead base s measurePath entry sp (table + 8) mem",
            b"`argvPathRun`",
            b"TypeMismatch",
        )

    def test_argv_index_step(self):
        self.reject_fragment(
            "MeasureArgv.antt",
            "table (encodeWrap (i + 1)) after final",
            "table (encodeWrap (i + 2)) after final",
            b"`argvVisitsRun`",
            b"RewriteNoOccurrence",
        )

    def test_measure_empty_exit(self):
        self.reject_fragment(
            "MeasureBlock.antt",
            "(n ≡ 0) × (measureGate n ≡ 1042)",
            "(n ≡ 0) × (measureGate n ≡ 1011)",
            b"`measureVisitsRun`",
            b"TypeMismatch",
        )

    def test_measure_cursor_table(self):
        self.reject_fragment(
            "MeasureBlock.antt",
            "s.start (measureCursors base rest i)",
            "s.end (measureCursors base rest i)",
            b"`measureVisitsRun`",
            b"TypeMismatch",
        )

    def test_measure_repeat_visit(self):
        self.reject_fragment(
            "MeasureBlock.antt",
            "measureVisits base rest entry sp s.end (envDec n)",
            "measureVisits base rest entry sp pos (envDec n)",
            b"`measureVisitsRun`",
            b"TypeMismatch",
        )

    def test_measure_stale_count(self):
        self.reject_fragment(
            "MeasureBlock.antt",
            "measureVisits base rest entry sp s.end (envDec n)",
            "measureVisits base rest entry sp s.end n",
            b"`measureVisitsRun`",
            b"TypeMismatch",
        )

    def test_measure_env_gate(self):
        self.reject_measure_byte(1010, 30, b"`argMeasure0_1006`")

    def test_measure_env_reload(self):
        self.reject_measure_byte(1025, 88, b"`argMeasure0_1021`")

    def test_measure_env_back_edge(self):
        self.reject_measure_byte(1041, 0xDB, b"`argMeasure0_1021`")

    def test_measure_index_scale(self):
        self.reject_measure_byte(970, 0xB6, b"`argMeasure0_967`")

    def test_measure_path_register(self):
        self.reject_measure_byte(990, 0x0F, b"`argMeasure0_988`")

    def test_measure_cursor_offset(self):
        self.reject_measure_byte(1015, 88, b"`argMeasure0_1011`")

    def test_measure_arg_call(self):
        self.reject_measure_byte(972, 0x64, b"`argMeasure0_971`")

    def test_measure_path_call(self):
        self.reject_measure_byte(992, 0x50, b"`argMeasure0_991`")

    def test_measure_env_call(self):
        self.reject_measure_byte(1017, 0x37, b"`argMeasure0_1016`")

    def test_measure_clear(self):
        self.reject_measure_byte(1333, 0xC9, b"`argMeasure0_1331`")

    def test_measure_target(self):
        self.reject_measure_byte(1335, 7, b"`argMeasure0_1331`")

    def test_measure_post_add(self):
        self.reject_measure_byte(1343, 104, b"`argMeasure0_1339`")

    def test_measure_input_alias(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "span.end ≤ s.register StoreSp - 8",
            "span.end ≤ s.register StoreSp - 7",
            b"`measureRead`",
        )

    def test_measure_outer_ret(self):
        self.reject_measure_byte(1344, 0x90, b"`argMeasureRun0`")

    def test_measure_add_source(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "readWord 8 addr s.bytes + s.register StoreAx",
            "readWord 8 addr s.bytes + s.register StoreCx",
            b"`measureLeave`",
            b"RewriteNoOccurrence",
        )

    def test_measure_outer_slot(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "readWord 8 (s.register StoreSp) s.bytes ≡ back",
            "readWord 8 (s.register StoreSp + 8) s.bytes ≡ back",
            b"`measureLeave`",
            b"TypeMismatch",
        )

    def test_measure_saved_cursor(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "≡ measureOne site entry (caller.register StoreSp) cursor cs mem",
            "≡ measureOne site entry (caller.register StoreSp) (cursor + 1) cs mem",
            b"`measureMemory`",
            b"TypeMismatch",
        )

    def test_measure_missing_nul(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "measureAx [] acc = (widthResult widthCode 0 acc).2",
            "measureAx [] acc = acc",
            b"`measureAxRun`",
            b"TypeMismatch",
        )

    def test_measure_write_guard(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "widthGuard widthCode 0 limit step.1",
            "widthGuard widthCode 1 limit step.1",
            b"`measureAxRun`",
            b"TypeMismatch",
        )

    def test_measure_total_slot(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "encodeWrap (sp - 8 + 112)",
            "encodeWrap (sp - 8 + 111)",
            b"`measureOneRun`",
        )

    def test_measure_save_overlap(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "stored 8 (sp + 96) cursor mem",
            "stored 8 (sp + 87) cursor mem",
            b"`measureSaveKeeps`",
            b"TypeMismatch",
        )

    def test_measure_path_missing(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "measureCopy (cs ∷ rest) = [ cs ]",
            "measureCopy (cs ∷ rest) = []",
            b"`measureCopySize`",
        )

    def test_measure_inner_return(self):
        self.reject_fragment(
            "MeasureFrame.antt",
            "stored 8 (sp - 16) (entry + 1339) outer",
            "stored 8 (sp - 16) (entry + 1338) outer",
            b"`measureOneRun`",
            b"TypeMismatch",
        )

    def test_begin_pointer(self):
        self.reject_reader(440, 80, b"`argBegin0Code`")

    def test_begin_count(self):
        self.reject_reader(445, 72, b"`argBegin0Code`")

    def test_begin_slot_overlap(self):
        self.reject_reader_overlap(
            "(di + 8 ≤ sp + 72)",
            "(di + 7 ≤ sp + 72)",
            claim=b"`argBegin0`",
        )

    def test_begin_code_overlap(self):
        self.reject_reader_overlap(
            "(di + 8 ≤ p.base +",
            "(di + 7 ≤ p.base +",
            claim=b"`argBegin0`",
        )

    def test_env_count_branch(self):
        self.reject_reader(450, 30, b"`argGate0Code`")

    def test_env_loop_target(self):
        self.reject_reader(481, 0xDD, b"`argEnv0Code`")

    def test_env_double_decrement(self):
        self.reject_fragment(
            "EnvScan.antt",
            "encodeWrap (n + 2 ^ 64 - 1)",
            "encodeWrap (n + 2 ^ 64 - 2)",
            b"`envCycleRun`",
        )

    def test_env_reload(self):
        self.reject_reader(465, 88, b"`argEnv0Code`")

    def test_env_scan_branch(self):
        self.reject_reader(476, 0xF6, b"`argEnv0Code`")

    def test_env_cursor_overlap(self):
        self.reject_fragment(
            "EnvScan.antt",
            "(di + 8 ≤ sp + 96)",
            "(di + 7 ≤ sp + 96)",
            b"`envSlots`",
        )

    def test_env_short_return(self):
        self.reject_fragment(
            "EnvScan.antt",
            "dst + argMeasure cs ≤ limit",
            "dst + argMeasure cs ≤ limit + 1",
            b"`envResume`",
            b"TypeMismatch",
        )

    def test_env_scan_output_overlap(self):
        self.reject_fragment(
            "EnvScan.antt",
            "(sp + 112 ≤ dst)",
            "(sp + 111 ≤ dst)",
            b"`envResume`",
        )

    def test_input_arg(self):
        self.reject_reader(414, 0xB6, b"`argInput0Code`")

    def test_input_env(self):
        self.reject_reader(455, 88, b"`argInput0Code`")

    def test_input_path(self):
        self.reject_reader(516, 51, b"`argInput0Code`")

    def test_input_store(self):
        self.reject_reader(572, 0x27, b"`argInput0Code`")

    def test_setup_destination(self):
        self.reject_reader(579, 0xE0, b"`argSetup0Code`")

    def test_setup_limit_slot(self):
        self.reject_reader(584, 88, b"`argSetup0Code`")

    def test_setup_register(self):
        self.reject_reader(582, 0x44, b"`argSetup0Code`")

    def test_setup_missing_limit(self):
        from argument_layout import reader_claim

        def changed(data, index, entry):
            original = reader_claim(data, index, entry)
            altered = original.replace(
                "readWord 8 (prior.register StoreSp + 96)",
                "readWord 8 (prior.register StoreSp + 88)",
            )
            self.assertNotEqual(original, altered)
            return altered

        self.reject_model(
            patch("argument_layout.reader_claim", changed),
            b"Lib.antt:",
            b"`argReader0`",
        )
