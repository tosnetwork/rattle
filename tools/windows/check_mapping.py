# Copyright 2026 TOS Network
"""Check the console layout assumptions of experimental x64 images in AnTT."""

import argparse
import hashlib
import shutil
import subprocess
from contextlib import ExitStack
from pathlib import Path
from struct import unpack_from
from tempfile import TemporaryDirectory

from pe import check_image

HERE = Path(__file__).resolve().parent
PROJECT = HERE / "mapping"


def instance(data, index, ffi=False, *, tls_result=False, cpu_start=False):
    slots = check_image(data)
    pe = unpack_from("<I", data, 60)[0]
    opt = pe + 24
    sections = opt + 240
    text = unpack_from("<I", data, sections + 40 + 12)[0]
    writable = unpack_from("<I", data, sections + 80 + 12)[0]
    imports = unpack_from("<I", data, sections + 120 + 12)[0]
    zeros = unpack_from("<I", data, sections + 120 + 20)[0]
    size = unpack_from("<I", data, opt + 56)[0]
    entry = unpack_from("<I", data, opt + 16)[0]
    base = unpack_from("<Q", data, opt + 24)[0]
    iat, width = unpack_from("<II", data, opt + 112 + 12 * 8)
    # This runtime profile uses a forward RIP-relative LEA into RCX, then
    # LEA R15,[RCX+16]. Check the displacement against the layout in AnTT.
    prefix = data[entry : entry + 11]
    if (
        prefix[:3] != bytes.fromhex("488d0d")
        or prefix[7:] != bytes.fromhex("4c8d7910")
        or prefix[6] >= 128
    ):
        raise ValueError("unexpected x64 entry prefix")
    disp = unpack_from("<i", prefix, 3)[0]
    tls = [rva for rva, key in slots.items() if key == ("kernel32.dll", "TlsAlloc")]
    if len(tls) != 1:
        raise ValueError("expected a unique kernel32.dll!TlsAlloc import")
    slot = tls[0]
    if entry + 57 > writable:
        raise ValueError("TLS call outside text")
    start = entry + 11
    setup = []
    for length in (4, 4, 2, 4, 5, 5, 5, 3, 7):
        setup.append(tuple(data[start : start + length]))
        start += length
    call = tuple(data[start : entry + 57])
    # Only decimal numerals from validated, fixed-width fields enter source.
    model = f"""
abbrev sample{index} : Layout
sample{index} = record {{
  text = {text};
  writable = {writable};
  zeros = {zeros};
  imports = {imports};
  size = {size};
  entry = {entry};
  headers = omega;
  start = omega;
  limit = omega;
  initialized = omega;
  ordered = omega;
  present = omega;
  fits = omega }}

length{index} : file_size sample{index} ≡ {len(data)}
length{index} = refl

slot{index} : ({entry} < {iat}) × ({iat} + {width} ≤ {size})
  × ({zeros} + {iat - imports} + {width} ≤ {len(data)})
slot{index} = import_slot sample{index} {iat - imports} {width} omega omega

cell{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
  → ((j : ℕ) → j < 16 → file ({zeros} + j) ≡ blank)
  → (i : ℕ) → i < 16
  → bind_iat {iat} {width} (load sample{index} file blank) replacement ({imports} + i) ≡ blank
cell{index} file blank replacement =
  runtime_cell_zero sample{index} file blank replacement {iat} {width} refl omega

first{index} : {{A : Type 0}} (file : ℕ → A) (blank : A)
  → ({base} + {entry} < 18446744073709551616)
    × ({entry} < {len(data)})
    × (load sample{index} file blank (({base} + {entry}) - {base}) ≡ file {entry})
first{index} file blank = entry_at_base sample{index} file blank {base} omega

encoding{index} : entry_bytes {disp} omega ≡ {tuple(prefix)}
encoding{index} = refl

address{index} : (b : ℕ) → b + {size} ≤ 18446744073709551616
  → (b + {entry} + 7 + {disp} ≡ b + {imports})
    × (b + {entry} + 7 + {disp} + 16 ≡ b + {iat})
    × (b + {iat} < 18446744073709551616)
    × (b + {iat} + {width} ≤ 18446744073709551616)
address{index} = entry_imports sample{index} {disp} {iat} {width}
    omega omega refl refl omega omega

prefix{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
  → (i : ℕ) → i < 11
  → resolve sample{index} (load sample{index} file blank) replacement ({entry} + i) ≡ file ({entry} + i)
prefix{index} file blank replacement =
  prefix_preserved sample{index} file blank replacement omega

setup{index} : tls_setup ≡ {tuple(setup)}
setup{index} = refl

call{index} : tls_call ≡ {call}
call{index} = refl

startup{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
  → (i : ℕ) → i < 57
  → resolve sample{index} (load sample{index} file blank) replacement ({entry} + i) ≡ file ({entry} + i)
startup{index} file blank replacement i small =
  resolved_text sample{index} file blank replacement ({entry} + i) omega omega

target{index} : {{A : Type 0}} (image replacement : ℕ → A)
  → (b : ℕ) → b + {size} ≤ 18446744073709551616
  → (i : ℕ) → i < 8
  → (b + {iat} + 160 + i ≡ b + {slot} + i)
    × (b + {slot} + i < 18446744073709551616)
    × (resolve sample{index} image replacement ({slot} + i) ≡ replacement (176 + i))
target{index} image replacement =
  tls_target sample{index} image replacement {iat} {width} {slot} refl refl omega omega

after{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
  → resolve sample{index} (load sample{index} file blank) replacement {entry} ≡ file {entry}
after{index} file blank replacement =
  resolved_text sample{index} file blank replacement {entry} omega omega
"""

    resource, extent = unpack_from("<II", data, opt + 112 + 2 * 8)
    if extent:
        end = imports + unpack_from("<I", data, sections + 120 + 8)[0]
        page = unpack_from("<I", data, sections + 160 + 8)[0]
        raw = unpack_from("<I", data, sections + 160 + 20)[0]
        model += f"""
resource{index} : {{A : Type 0}} (file : ℕ → A) (blank : A)
  → (i : ℕ) → i < {page}
  → ({raw} + i < {len(data)}) × (load sample{index} file blank ({resource} + i) ≡ file ({raw} + i))
resource{index} file blank i small =
    let copy = import_copy sample{index} file blank ({resource} + i) omega omega in
    let offset : {raw} + i ≡ {zeros} + ({resource} + i - {imports}) = omega in
    (omega, rw offset copy.1)

boundResource{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
  → (i : ℕ) → i < {page}
  → bind_imports sample{index} (load sample{index} file blank) replacement {end} ({resource} + i)
      ≡ file ({raw} + i)
boundResource{index} file blank replacement i small =
    let offset : {raw} + i ≡ {zeros} + ({resource} + i - {imports}) = omega in
    rw offset (bound_resource sample{index} file blank replacement {end} ({resource} + i) omega omega omega)
"""

    if unpack_from("<H", data, pe + 6)[0] == 7:
        for tag, section in (("Pdata", 5), ("Xdata", 6)):
            page, rva, _, raw = unpack_from("<4I", data, sections + 40 * section + 8)
            model += f"""
unwind{tag}{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
  → (i : ℕ) → i < {page}
  → ({raw} + i < {len(data)}) × ({rva} + i < {size})
     × (bind_imports sample{index} (load sample{index} file blank) replacement {end} ({rva} + i)
      ≡ file ({raw} + i))
unwind{tag}{index} file blank replacement i small =
    let offset : {raw} + i ≡ {zeros} + ({rva} + i - {imports}) = omega in
    (omega, omega, rw offset (bound_resource sample{index} file blank replacement {end} ({rva} + i) omega omega omega))
"""
    if tls_result or cpu_start:
        from tls_result import result_claims

        model += result_claims(data, slots, entry, writable, iat, size, index)
    if cpu_start:
        from cpu_start import cpu_claims

        model += cpu_claims(data, slots, entry, writable, iat, size, index)
    if ffi:
        from ffi_frame import frames

        model += frames(data, slots, text, writable, imports, index)
    return model


def heap_claims(data, routines, index):
    from itertools import pairwise

    from acceptance import check_linked_runtime
    from release_check import release_claims

    # Offset in the digest-pinned system_call blob, never an unconstrained
    # search for an instruction sequence elsewhere in the executable.
    _, dispatch = check_linked_runtime(data, routines)
    start = dispatch + 564
    offsets = (0, 7, 11, 17, 20, 24, 26, 30, 35, 39, 45, 49)
    if len(routines[1]) < 1610:
        raise ValueError("release check outside dispatch")
    parts = tuple(tuple(data[start + a : start + b]) for a, b in pairwise(offsets))
    gate = tuple(data[dispatch + 175 : dispatch + 188])
    error = tuple(data[dispatch + 408 : dispatch + 417])
    branches = tuple(data[dispatch + 613 : dispatch + 627])
    return (
        release_claims(data, dispatch, index)
        + f"""
mmapTargets{index} : (b : ℕ) → b + sample{index}.size ≤ 18446744073709551616
    → let pc = b + {dispatch} in
       (pc + 1610 < 18446744073709551616)
       × (pc + 188 + mmap_forward ≡ pc + 564)
       × (pc + 622 + mmap_to_error - 4294967296 ≡ pc + 408)
       × (pc + 627 + mmap_to_done - 4294967296 ≡ pc + 417)
mmapTargets{index} b fits = (omega, omega, omega, omega)

mmapGate{index} : mmap_gate ≡ ({gate[:4]}, {gate[4:9]}, {gate[9:]})
mmapGate{index} = refl

mmapBranches{index} : mmap_branches ≡ ({branches[:5]}, {branches[5:9]}, {branches[9]}, {branches[10:]})
mmapBranches{index} = refl

mmapFailure{index} : mmap_failure ≡ ({error[:3]}, {error[3:7]}, {error[7:]})
mmapFailure{index} = refl

heapBytes{index} : heap_encoding ≡ {parts}
heapBytes{index} = refl

heapText{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
    → (i : ℕ) → i < 1610
    → resolve sample{index} (load sample{index} file blank) replacement ({dispatch} + i)
      ≡ file ({dispatch} + i)
heapText{index} file blank replacement i bound =
    resolved_text sample{index} file blank replacement ({dispatch} + i) omega omega
"""
    )


def check(
    antt,
    images,
    ffi=False,
    *,
    tls_result=False,
    cpu_start=False,
    heap=None,
    return_sample=False,
    baseline_return=False,
    winuser_exit=None,
    contract_spec=None,
    win_call=None,
):
    if win_call is not None and (not images or not (return_sample or baseline_return)):
        raise ValueError("WinCall requires return fixtures")
    if contract_spec is not None and not (return_sample or baseline_return):
        raise ValueError("contract specification requires a return fixture")
    if winuser_exit is not None and (
        not images or not (return_sample or baseline_return)
    ):
        raise ValueError("exit replay requires return fixtures")
    if return_sample and baseline_return:
        raise ValueError("choose one return fixture")
    if (return_sample or baseline_return) and heap is None:
        raise ValueError("return sample requires linked runtime bytes")
    if heap is not None:
        from build_runtime import read_routines

        routines = read_routines(heap)
        cpu_start = True  # includes the kernel32!VirtualAlloc slot at IAT + 8
    # Keep the same relative mounts as the checked-in project.
    with ExitStack() as stack, TemporaryDirectory(dir=HERE) as directory:
        root = Path(directory)
        shutil.copyfile(PROJECT / "antt-project.json", root / "antt-project.json")
        (root / "src").mkdir()
        model = (PROJECT / "src/Lib.antt").read_text(encoding="utf-8")
        if heap is not None:
            from heap_cases import selector_checks

            model += selector_checks()
        if baseline_return or return_sample:
            from stack_memory import stack_source

            if contract_spec is None:
                contract_spec = (HERE / "return_spec.antt").read_bytes()
            (root / "src/Contract.antt").write_bytes(contract_spec)
            model = (
                "mod Contract\nfrom WindowsMapping.Contract use expected as contractExpected\n"
                "mod Stack\nfrom std.Path use ◌∙◌, ap\nfrom WindowsMapping.Stack use little_word, ExitPush, exit_push, StackResult, below_limit, guard_pass, guard_trap, stack_roundtrip, stack_final, stack_keeps, stack_byte, stack_output, stack_read_result, stored, stored_writes, load as readWord, load_cong\n"
                + model
            )
            (root / "src/Stack.antt").write_text(
                stack_source(), encoding="utf-8", newline="\n"
            )
        if return_sample:
            from leaf_step import leaf_source

            model = (
                "mod Leaf\nfrom WindowsMapping.Leaf use Core, Rsp, LeafResult, leaf_run, Fetched, pushed, push_keeps, leaf_output, fetched_output\n"
                + model
            )
            (root / "src/Leaf.antt").write_text(
                leaf_source(stores=win_call is not None), encoding="utf-8", newline="\n"
            )
        if baseline_return:
            from leaf_step import leaf_source

            model = (
                "mod Frame\nfrom WindowsMapping.Frame use FrameRun, frame_run, frameAx, frame_ax, FrameReturns, frame_returns, FrameEntries, frame_entries, CallEdge, call_edge, candidateBelow, candidateBelow_ok, frameNext, decodeFrame, operation, compareLimit, jumpLess, Relative, Call, Ret, MovAbs, saveBp, setBp, candidateSp, setSp, spillAx, reloadAx, restoreSp, restoreBp, extendAx, Rax\n"
                + model
            )
            (root / "src/Frame.antt").write_text(
                leaf_source(frames=True, stores=win_call is not None),
                encoding="utf-8",
                newline="\n",
            )
        digests = []
        for index, image in enumerate(images):
            data = image.read_bytes()
            if heap is not None:
                check_image(data, require_unwind=True)
            model += instance(
                data, index, ffi, tls_result=tls_result, cpu_start=cpu_start
            )
            if heap is not None:
                model += heap_claims(data, routines, index)
            if return_sample or baseline_return:
                from return_sample import claims

                observed = None
                if winuser_exit is not None:
                    from winuser_exit import mount, observation

                    repository, records = winuser_exit
                    observed = observation(data, records[image])
                    if index == 0:
                        model = (
                            mount(
                                stack,
                                root,
                                repository,
                                data,
                                growth=win_call is not None,
                            )
                            + model
                        )
                if win_call is not None and index == 0:
                    from win_call import mount as mount_call

                    step = "Frame" if baseline_return else "Leaf"
                    model = mount_call(win_call, root) + model
                    model = (
                        "from WindowsMapping.Stack use read_back, wrap as encodeWrap\n"
                        f"from WindowsMapping.{step} use Core as StoreCore, Register as StoreReg, Rcx as StoreCx, Rsi as StoreSi, R8 as Store8, R9 as Store9, encoderSetup, encoderInputs, measureEnter, measureCalled, measureCall, measureInvoke, measureInvoked, measureInvokeRun, InputPath, inputArg, inputPath, inputEnv, measureReady, measureRoom, measurePointer, measureSaved, measureReload, envSave, envFinish, envSaveEffect, envBegin, envBeginReads, inputSp, inputKeeps, inputReady, inputCall, inputRoom, inputPrior, inputPointer, inputResult, inputRun, Rdi as StoreDi, Rax as StoreAx, R13 as Store13, R14 as Store14, TableOp, tableReg, tableZero, decodeTable, tableNext, tableStep, tableValue, tableOffset, tableEffect, decodeClear, clearEax, clearResult, decodeAdvance, nextDi, advanceDi, nextDiFits, Rsp as StoreSp, convertOK, convertFinish, envReload, convertBad, convertSuccess, convertFailure, encoderEnter, encoderCall, encoderCalls, encoderPop, encoderReturns, encoderReturn, set_register as encodeSet\n"
                        "from Prim.Native.Nat use zero, suc\n"
                        "from native.Nat use div-div-eq-div-mul, pow-succ'\n"
                        "from std.Option use some\n" + model
                    )
                    model += (PROJECT / "Startup.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "Arguments.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "Encoding.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "Vector.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "Utf16.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "Payload.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "EncoderRead.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "Table.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "StoreBridge.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "EncodeLoop.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "WidthStep.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "EncoderScratch.antt").read_text(
                        encoding="utf-8"
                    )
                    model += (PROJECT / "EncoderBits.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "ScratchLoop.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "LiveReader.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "EnvScan.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "EnvCount.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "MeasureFrame.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "MeasureBlock.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "MeasureArgv.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "MeasureSize.antt").read_text(encoding="utf-8")
                    model += (PROJECT / "Grow.antt").read_text(encoding="utf-8")
                model += claims(
                    data,
                    routines,
                    index,
                    baseline=baseline_return,
                    observed=observed,
                    win_call=win_call is not None,
                )
            digests.append((image, hashlib.sha256(data).hexdigest()))
        (root / "src/Lib.antt").write_text(model, encoding="utf-8", newline="\n")
        subprocess.run(
            [antt, "check", "--no-cache", "-j", "4", root / "src"], check=True
        )
        for path, digest in digests:
            print(f"Layout only  {digest}  {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--antt", type=Path, required=True)
    parser.add_argument(
        "--ffi", action="store_true", help="require the MSVC ABI fixture"
    )
    parser.add_argument(
        "--tls-result",
        action="store_true",
        help="require local DWORD normalization and TLS failure path",
    )
    parser.add_argument(
        "--cpu-start",
        action="store_true",
        help="include --tls-result and require x64 processor and main stack checks",
    )
    parser.add_argument(
        "--heap",
        type=Path,
        metavar="BLOBS",
        help="include --cpu-start and check sys_mmap and sys_munmap against the generated blobs.rt",
    )
    parser.add_argument(
        "--return-sample",
        action="store_true",
        help="require the Dev/O3 constant return fixture and --heap",
    )
    parser.add_argument(
        "--baseline-return",
        action="store_true",
        help="require the Baseline return fixture and --heap",
    )
    parser.add_argument(
        "--win-call",
        type=Path,
        help="Foundation checkout for the return fixture WinCall entry proof",
    )
    parser.add_argument("images", type=Path, nargs="+")
    args = parser.parse_args()
    try:
        check(
            args.antt.resolve(strict=True),
            args.images,
            args.ffi,
            tls_result=args.tls_result,
            cpu_start=args.cpu_start,
            heap=args.heap,
            return_sample=args.return_sample,
            baseline_return=args.baseline_return,
            win_call=args.win_call,
        )
    except subprocess.CalledProcessError as error:
        raise SystemExit(error.returncode) from error
