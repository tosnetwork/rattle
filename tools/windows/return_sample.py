# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Bind a constant-result contract example to its Windows x64 linked bytes."""

import hashlib
import subprocess
from pathlib import Path
from struct import unpack_from

from acceptance import check_linked_runtime
from bootstrap import LEVELS, LIBRARIES, compile_program, graph
from exit_route import route
from pe import check_image


def claims(data, routines, index, *, baseline=False, observed=None, win_call=False):
    start, dispatch = check_linked_runtime(data, routines)
    slots = check_image(data)
    opt = unpack_from("<I", data, 60)[0] + 24
    text = unpack_from("<I", data, opt + 240 + 40 + 12)[0]
    writable = unpack_from("<I", data, opt + 240 + 80 + 12)[0]
    iat, width = unpack_from("<II", data, opt + 112 + 12 * 8)
    # The canonical launch sequence calls main, moves RAX to RDI, selects
    # exit_group, reserves the red zone and calls the dispatch LEA.
    # The main call follows 597 bytes of common startup after the pinned prefix.
    call = start + len(routines[0]) + 597
    if (
        not text + 6
        <= start - 7
        < call
        < call + 23
        <= dispatch - 7
        < dispatch + 1628
        <= writable
    ):
        raise ValueError("unexpected return sample layout")
    if data[call] != 0xE8 or data[call + 5 : call + 19] != bytes.fromhex(
        "488bf8b8e7000000488d642480e8"
    ):
        raise ValueError("unexpected main or exit call")
    if data[dispatch - 7 : dispatch - 4] != bytes.fromhex("488d0d"):
        raise ValueError("unexpected dispatch LEA")
    if data[dispatch + 175 : dispatch + 179] != bytes.fromhex("4c8d7910"):
        raise ValueError("unexpected dispatch IAT setup")
    if data[dispatch + 309 : dispatch + 320] != bytes.fromhex("3de70000000f840a050000"):
        raise ValueError("unexpected exit_group selector")
    if data[dispatch + 1610 : dispatch + 1628] != bytes.fromhex(
        "89fa48c7c1ffffffff41ff97b00100000f0b"
    ):
        raise ValueError("unexpected exit_group handler")
    if slots.get(iat + 432) != ("kernel32.dll", "TerminateProcess"):
        raise ValueError("unexpected termination import")
    back = unpack_from("<I", data, call + 1)[0]
    forward = unpack_from("<I", data, call + 19)[0]
    imports = unpack_from("<I", data, dispatch - 4)[0]
    if baseline:
        from baseline_return import frames
        from frame_fetch import frame_fetch

        main, trap, model = frames(data, text, start - 7, call, dispatch, index)
        model += frame_fetch(data, index, call, main, text + 16, trap)
    else:
        from leaf_fetch import fetch_claim

        main = text
        immediate = unpack_from("<I", data, text + 1)[0]
        body = tuple(data[text : text + 6])
        model = f"""
abbrev contractLeafBytes{index} : ℕ × ℕ × ℕ × ℕ × ℕ × ℕ
contractLeafBytes{index} = ({body[0]}, {body[1]}, {body[2]}, {body[3]}, {body[4]}, {body[5]})

returnBody{index} : contractLeafBytes{index} ≡ (184, 3, 0, 0, 0, 195)
returnBody{index} = refl

leafExecution{index} : (s : Core) (b : ℕ) → 8 ≤ s.register Rsp
  → b + sample{index}.size ≤ 140737488355328
  → LeafResult s (b + {call + 5}) {back} (b + {main}) {immediate}
unfolding WindowsMapping.Leaf.sign_extend
leafExecution{index} s b room fits =
  leaf_run s (b + {call + 5}) {back} (b + {main}) {immediate}
    room omega omega omega refl

"""
        model += fetch_claim(data, index, call, main, back, immediate)
    inputs = (data, index, call, dispatch, iat, main, back, baseline)
    if win_call:
        from argument_layout import argument_claims
        from win_load import projection

        model += projection(data, index, slots)
        model += argument_claims(data, index, slots)
        model += route(*inputs, win_call=True, observed=observed)
    else:
        model += (
            route(*inputs) if observed is None else route(*inputs, observed=observed)
        )
    return (
        model
        + f"""
returnCalls{index} : (b : ℕ) → b + sample{index}.size ≤ 18446744073709551616
  → (2147483648 ≤ {back})
    × (b + {call} + 5 + {back} ≡ b + {main} + 4294967296)
    × ({forward} < 2147483648)
    × (b + {call} + 23 + {forward} ≡ b + {dispatch - 7})
    × ({imports} < 2147483648)
    × (b + {dispatch} + {imports} ≡ b + sample{index}.imports)
    × (b + {dispatch} + 320 + 1290 ≡ b + {dispatch} + 1610)
    × (b + sample{index}.imports + 16 + 432 ≡ b + {iat + 432})
    × ({iat + 440} ≤ {iat + width})
    × (b + {iat + width} ≤ 18446744073709551616)
returnCalls{index} b fits = (omega, omega, omega, omega, omega, omega, omega, omega, omega, omega)

returnText{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
  → (i : ℕ) → {text} ≤ i → i < {dispatch + 1628}
  → resolve sample{index} (load sample{index} file blank) replacement i ≡ file i
returnText{index} file blank replacement i lo hi =
  resolved_text sample{index} file blank replacement i omega omega
"""
    )


def build_images(directory, source, compiler):
    work = directory / "return-sample"
    work.mkdir()
    dual = work / "sample.rt"
    dual.write_bytes(b'#![targets("x86_64-linux", "x86_64-windows")]\n' + source)
    main = work / "entry.rt"
    main.write_bytes(
        b'#![targets("x86_64-linux", "x86_64-windows")]\nfn main() -> u8 { sample::get() }\n'
    )
    inputs = [
        f"{name}={','.join([path.as_posix(), *deps])}"
        for name, path, deps in graph(work, root="library/std")
    ]
    if ",".join(row.partition("=")[0] for row in inputs) != LIBRARIES:
        raise ValueError("unexpected return sample library graph")
    inputs.extend(
        [f"sample={dual.as_posix()},core", f"entry={main.as_posix()},core,std,sample"]
    )
    images = {}
    for level in LEVELS:
        image = work / (level + ".exe")
        compile_program(
            compiler,
            image,
            inputs,
            "entry",
            level,
            4,
        )
        images[level] = image
    return images


def exercise(directory, source, spec, *, repository=None, win_call=None):
    from check_mapping import check

    images = build_images(
        directory, source, Path("build/windows-native/stage3.exe").resolve()
    )

    def verify(replay=None):
        antt = Path("../antt/target/debug/antt.exe").resolve()
        blobs = Path("compiler/backend/runtime_windows/src/blobs.rt")
        check(
            antt,
            [images["dev"], images["O3"]],
            heap=blobs,
            return_sample=True,
            winuser_exit=replay,
            win_call=win_call if replay is not None else None,
            contract_spec=spec,
        )
        check(
            antt,
            [images["baseline"]],
            heap=blobs,
            baseline_return=True,
            winuser_exit=replay,
            win_call=win_call if replay is not None else None,
            contract_spec=spec,
        )

    identities = {
        image: hashlib.sha256(image.read_bytes()).digest() for image in images.values()
    }
    verify()
    records = {}
    for image in images.values():
        digest = identities[image]
        if hashlib.sha256(image.read_bytes()).digest() != digest:
            raise ValueError("return fixture changed before execution")
        run = subprocess.run(
            [image.resolve()], check=False, capture_output=True, timeout=60
        )
        if run.returncode != 3 or run.stdout or run.stderr:
            raise ValueError(f"unexpected contract sample result {run!r}")
        records[image] = (digest, run.returncode)
    if repository is not None:
        verify((repository, records))
        for image, (digest, status) in records.items():
            print("WinUser permitted exit", status, digest.hex(), image, flush=True)
