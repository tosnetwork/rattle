# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Decode the ordered EAX checks up to exit_group in the pinned dispatch."""

from struct import unpack_from

import dispatch_branches
import dispatch_entry
import dispatch_spills
from leaf_fetch import fetch_inputs


def check_comparisons(data, dispatch):
    pos = dispatch + 179
    end = dispatch + 320
    count = 0
    while pos < end:
        if data[pos : pos + 2] == b"\x83\xf8":
            pos += 3
        elif data[pos] == 0x3D:
            pos += 5
        else:
            raise ValueError("unexpected dispatch comparison")
        if data[pos : pos + 2] != b"\x0f\x84":
            raise ValueError("unexpected dispatch branch")
        pos += 6
        dest = pos + unpack_from("<i", data, pos - 4)[0]
        if not dispatch <= dest < len(data):
            raise ValueError("unexpected dispatch target")
        count += 1
    if pos != end or count != 15:
        raise ValueError("unexpected dispatch extent")


def route(
    data,
    index,
    call,
    dispatch,
    iat,
    main,
    back,
    baseline,
    *,
    observed=None,
    win_call=False,
):
    check_comparisons(data, dispatch)
    selector = unpack_from("<I", data, call + 9)[0]
    slot = unpack_from("<i", data, dispatch + 1622)[0]
    guard_claim = guard_proof = execution = ""
    if baseline:
        guard_claim = (
            f"frameFetched{index} m b s bp limit × guardsPassed{index} b s limit × "
        )
        guard_proof = f"frameFetch{index} m file replacement b s bp limit omega low room separate mapped (baselineMemory{index} m b s bp limit omega low room word) bytes, bothPass{index} b s limit low room, "
        second = unpack_from("<I", data, main + 27)[0]
        initial = f"m s bp ax (b + {call + 5}) (b + {main + 31}) {back} {second}"
        guard_claim += f"FrameEntries {initial} limit × "
        guard_proof += f"frame_entries {initial} limit omega low, "
        run = f"{initial} baselineImmediate{index}"
        execution = f"  let ran = frame_run {run} omega low (baselineMemory{index} m b s bp limit omega low room word) in\n"
        guard_claim += f"frameCalls{index} b s × FrameRun {run} × FrameReturns {run} × "
        guard_proof += (
            f"frameControl{index} b s omega fits, "
            f"ran, frame_returns {run} ran omega omega, "
        )
        args = f"m s bp (b + {call + 5}) (b + {main + 31}) baselineImmediate{index}"
        rax = f"frameAx {run}"
        ax_proof = f"frame_ax {run} ran ∙ baselineValue{index}"
        keep = f"stack_byte {args} (b + i) omega omega"
        state = "(m : ℕ → ℕ) (s bp ax limit : ℕ)"
        state_names = "m s bp ax limit"
        binders = "m s bp ax limit file replacement fits low room word separate bound mapped bytes"
        image = f"(load sample{index} file 0)"
        resolved = f"(resolve sample{index} {image} replacement)"
        word_address = f"(b + {iat + slot})"
        before, lo, hi = "m", "(s - 184)", "(s + 8)"
        keep_byte = f"stack_byte {args} p (omega only room) outside"
        memory = f"(stack_final {args})"
        premise = f"""  → b + sample{index}.size ≤ 2 ^ 47
  → s + 8 ≤ 9223372036854775808 → limit + 184 ≤ s → bp < 18446744073709551616
  → (b + sample{index}.size ≤ s - 184) ⊎ (s + 8 ≤ b)
  → ((i : ℕ) → i < 8 → m (b + ({iat + slot} + i)) ≡ {resolved} ({iat + slot} + i))
  → ((i : ℕ) → sample{index}.text ≤ i → i < sample{index}.writable
     → m (b + i) ≡ {resolved} i)
  → frameFile{index} file"""
        result = f"stack_output {args}"
        proof = f"stack_read_result {args} (baselineMemory{index} m b s bp limit omega low room word) ∙ baselineValue{index}"
        word_proof = f"""stack_keeps {args} {word_address} omega omega
    ∙ load_cong 8 {iat + slot} {word_address} {resolved} m same
    ∙ exitWord{index} {image} replacement"""
        where = f"""
  where
    same : (i : ℕ) → i < 8
      → m (b + {iat + slot} + i) % 256 ≡ {resolved} ({iat + slot} + i) % 256
    same i inside =
      let addr : b + {iat + slot} + i ≡ b + ({iat + slot} + i) = omega in
      rw (addr, bound i inside) refl"""
    else:
        value = unpack_from("<I", data, main + 1)[0]
        args = f"s b {call} {back} {main} {value}"
        _, inputs, names = fetch_inputs(data, index, call, main)
        state = "(s : Core)"
        state_names = "s"
        binders = f"s file replacement {names} bound"
        image = f"(load sample{index} file 0)"
        resolved = f"(resolve sample{index} {image} replacement)"
        word_address = f"(b + {iat + slot})"
        before, lo, hi = "s.bytes", "(s.register Rsp - 8)", "(s.register Rsp)"
        keep_byte = f"(stored_writes 8 {lo} (b + ({call} + 5)) s.bytes).keeps p (omega only (room, outside))"
        memory = f"(pushed s b {call} {back}).bytes"
        premise = f"""{inputs}
  → ((i : ℕ) → i < 8 → s.bytes (b + ({iat + slot} + i)) ≡ {resolved} ({iat + slot} + i))"""
        result = f"leaf_output {args}"
        rax = result
        ax_proof = "code"
        keep = f"push_keeps s b {call} {back} i omega room"
        proof = f"fetched_output {args} (leafFetch{index} s b file replacement {names})"
        word_proof = f"load_cong 8 {iat + slot} {word_address} {resolved} {memory} same ∙ exitWord{index} {image} replacement"
        where = f"""
  where
    same : (i : ℕ) → i < 8
      → {memory} (b + {iat + slot} + i) % 256 ≡ {resolved} ({iat + slot} + i) % 256
    same i inside =
      let addr : b + {iat + slot} + i ≡ b + ({iat + slot} + i) = omega in
      let kept = push_keeps s b {call} {back} ({iat + slot} + i) omega room in
      rw (addr, kept, bound i inside) refl"""
    # The selector overwrites EAX after RDI has captured the return value.
    # Project the two moves on the same post-return image. The intervening
    # dispatcher must preserve RDI and the handler text.
    sites = [*range(call + 5, call + 13), dispatch + 1610, dispatch + 1611]
    # MOV RCX, imm32 and CALL [R15+disp32] both sign-extend.
    # The fixed dispatch entry supplies R15 before branch selection.
    handler = range(dispatch + 1612, dispatch + 1628)
    entry = dispatch_entry.sites(dispatch)
    parameters = state + " (file replacement : ℕ → ℕ)"
    file_premises = file_binders = ""
    for k, address in enumerate([*sites, *handler, *entry]):
        file_premises += f"\n  → file {address} ≡ {data[address]}"
        file_binders += f" x{k}"
    reads = ",\n        ".join(
        f"readExit {address} omega omega ∙ x{k}" for k, address in enumerate(sites)
    )
    where += f"""

    readExit : (i : ℕ) → sample{index}.text ≤ i → i < sample{index}.writable
      → {memory} (b + i) ≡ file i
    readExit i lo hi =
      {keep} ∙ mapped i lo hi ∙ resolved_text sample{index} file 0 replacement i lo hi"""
    regs = f"exitRegs{index} {memory} b ({rax})"
    fetch = ",\n        ".join(
        f"readExit {address} omega omega ∙ x{k}"
        for k, address in enumerate(handler, len(sites))
    )
    target = f"exitCall{index} {memory} b"
    setup = f"dispatchSetup{index} {memory} b"
    startup = ",\n        ".join(
        f"readExit {address} omega omega ∙ x{k}"
        for k, address in enumerate(entry, len(sites) + len(handler))
    )
    bridge = start_push = finish_push = ""
    if win_call:
        params = f"(afterSaves{index} {memory} sp regs) sp (b + {dispatch + 1619}) (b + {dispatch + 1626}) {word_address} (readWord 8 448 replacement)"
        args = f"{params} (dispatchFrame{index} {memory} gs ({setup}).1).1 ({target}).1.0 ({regs}).1.1"
        bridge = f" × Bound {args}"
        start_push = "let pushedCall = "
        finish_push = f""" in
     (pushedCall, bind {args} pushedCall
        (ap (λ p. (dispatchFrame{index} {memory} gs p.1).1 + 8 * 54) base ∙ address)
        (ap (λ p. p.1.0) decoded))"""
    ending = evidence = ""
    if observed is not None:
        ending = (
            f"\n    × (permittedExit ({target}).1.0 ({regs}).1.1 {observed} ≡ true)"
        )
        evidence = f", ap (λ c. permittedExit c.1.0 ({regs}).1.1 {observed}) decoded ∙ ap (λ r. permittedExit 18446744073709551615 r.1.1 {observed}) transfer ∙ observedExit"
    prefix = f"""
{dispatch_entry.projection(index, dispatch, iat)}
{dispatch_spills.projection(data, index, dispatch, iat + slot)}
abbrev exitRegs{index} : (ℕ → ℕ) → ℕ → ℕ → Bool × (ℕ × ℕ)
exitRegs{index} mem b rax =
  let valid = eqb (mem (b + {call + 5})) 72 && eqb (mem (b + {call + 6})) 139
    && eqb (mem (b + {call + 7})) 248 && eqb (mem (b + {call + 8})) 184
    && eqb (mem (b + {dispatch + 1610})) 137 && eqb (mem (b + {dispatch + 1611})) 250 in
  let rdi = rax in
  let eax = mem (b + {call + 9}) + 256 * (mem (b + {call + 10})
    + 256 * (mem (b + {call + 11}) + 256 * mem (b + {call + 12}))) in
  let edx = rdi % 4294967296 in
  (valid, (eax, edx))

abbrev exitCall{index} : (ℕ → ℕ) → ℕ → Bool × (ℕ × ℕ)
exitCall{index} mem b =
  let valid = eqb (mem (b + {dispatch + 1612})) 72 && eqb (mem (b + {dispatch + 1613})) 199
    && eqb (mem (b + {dispatch + 1614})) 193 && eqb (mem (b + {dispatch + 1619})) 65
    && eqb (mem (b + {dispatch + 1620})) 255 && eqb (mem (b + {dispatch + 1621})) 151
    && eqb (mem (b + {dispatch + 1626})) 15 && eqb (mem (b + {dispatch + 1627})) 11 in
  let extend = λ (v : ℕ). cond (ltb v 2147483648) v (v + 18446744069414584320) in
  let rcx = mem (b + {dispatch + 1615}) + 256 * (mem (b + {dispatch + 1616})
    + 256 * (mem (b + {dispatch + 1617}) + 256 * mem (b + {dispatch + 1618}))) in
  let disp = mem (b + {dispatch + 1622}) + 256 * (mem (b + {dispatch + 1623})
    + 256 * (mem (b + {dispatch + 1624}) + 256 * mem (b + {dispatch + 1625}))) in
  (valid, (extend rcx, extend disp))

{dispatch_branches.projection(data, index, dispatch)}
exitWord{index} : (image replacement : ℕ → ℕ)
  → readWord 8 {iat + slot} (resolve sample{index} image replacement) ≡ readWord 8 448 replacement
unfolding resolve
exitWord{index} image replacement =
  load_cong 8 448 {iat + slot} replacement (resolve sample{index} image replacement) same
  where
    same : (i : ℕ) → i < 8
      → resolve sample{index} image replacement ({iat + slot} + i) % 256 ≡ replacement (448 + i) % 256
    same i bound =
      let off : {iat + slot} + i - sample{index}.imports ≡ 448 + i = omega in
      rw ((ltb-eq-false_iff ({iat + slot} + i) sample{index}.imports).1 omega, off) refl

"""
    facts = f"""{guard_claim}(({regs}).0 ≡ true)
    × branchTrace{index} {memory} b ({regs}).1.0
    × (({regs}).1.1 ≡ contractExpected)
    × ({setup} ≡ (true, b + sample{index}.imports))
    × ((gs tls top : ℕ) → tls < 64 → gs + 5760 ≤ 18446744073709551616
      → 448 ≤ top → readWord 8 (b + sample{index}.imports + 8) {memory} ≡ tls
      → readWord 8 (gs + 5248 + 8 * tls) {memory} ≡ top
      → (gs + 5248 + 8 * tls + 8 ≤ 18446744073709551616)
        × ((dispatchFrame{index} {memory} gs ({setup}).1).0 + 448 ≡ top))
    × ((gs : ℕ) (regs : ℕ → ℕ) →
       let sp = (dispatchFrame{index} {memory} gs ({setup}).1).0 in
       (b + sample{index}.size ≤ sp) ⊎ (sp + 448 ≤ b)
       → spillTrace{index} {memory} file b sp regs
         × branchTrace{index} (afterSaves{index} {memory} sp regs) b ({regs}).1.0)
    × ((initial : ℕ → ℕ) (gs raw blocks : ℕ) (regs : ℕ → ℕ) →
       let sp = (dispatchFrame{index} {memory} gs ({setup}).1).0 in
       normalized raw < 64 → gs + 5760 ≤ 18446744073709551616
       → separate_teb sample{index} b gs
       → 32 < blocks → 16 * blocks < 18446744073709551616
       → (b + sample{index}.size + 520 ≤ 16 * blocks) ⊎ (16 * blocks ≤ b)
       → (tls_slot gs raw + 8 ≤ {lo}) ⊎ ({hi} ≤ tls_slot gs raw)
       → tlsSnapshot{index} initial {before} b gs raw (16 * blocks - 64)
       → ExitPush (afterSaves{index} {memory} sp regs) sp
           (b + {dispatch + 1619}) (b + {dispatch + 1626}) {word_address} (readWord 8 448 replacement){bridge})
    × ((gs : ℕ) → (dispatchFrame{index} {memory} gs ({setup}).1).1 + ({target}).1.1 ≡ b + {iat + 432})
    × (b + {iat + slot + 8} ≤ 18446744073709551616)
    × (readWord 8 {word_address} {memory} ≡ readWord 8 448 replacement)
    × ({target} ≡ (true, (18446744073709551615, {slot})))
    × (({result}) % 4294967296 ≡ contractExpected){ending}"""
    loaded = ""
    if win_call:
        from win_load import application

        prefix += f"""abbrev exitFacts{index} : (b : ℕ) {parameters} → Type 1
exitFacts{index} b {state_names} file replacement =
    {facts}

"""
        facts = f"exitFacts{index} b {state_names} file replacement"
        loaded = application(
            data,
            index,
            baseline,
            call,
            main,
            iat + slot,
            state,
            state_names,
            before,
            file_premises,
            file_binders,
        )
    return (
        prefix
        + f"""exitRequest{index} : (b : ℕ) {parameters}
{premise}{file_premises}
  → spillFile{index} file → branchFile{index} file
  → {facts}
exitRequest{index} b {binders}{file_binders} spills branches =
  let code : {result} ≡ 3 = {proof} in
{execution}  let returned : {rax} ≡ 3 = {ax_proof} in
  let transfer : {regs} ≡ (true, ({selector}, 3)) =
    rw ({reads}, returned) refl in
  let decoded : {target} ≡ (true, (18446744073709551615, {slot})) =
    rw ({fetch}) refl in
  let base : {setup} ≡ (true, b + sample{index}.imports) =
    rw ({startup}) refl in
  let address : b + sample{index}.imports + 16 + {slot} ≡ b + {iat + 432} = omega in
  let importWord : readWord 8 {word_address} {memory} ≡ readWord 8 448 replacement =
    {word_proof} in
  ({guard_proof}ap (λ r. r.0) transfer,
   exitChoice{index} {memory} file b ({regs}).1.0 readExit branches (ap (λ r. r.1.0) transfer),
   ap (λ r. r.1.1) transfer,
   base,
   (λ gs tls top small fits space slot stack.
     let frame = dispatchStack{index} {memory} gs (b + sample{index}.imports) tls top small fits space slot stack in
     (frame.0, ap (λ p. (dispatchFrame{index} {memory} gs p.1).0 + 448) base ∙ frame.1)),
   (λ gs regs separate.
     let sp = (dispatchFrame{index} {memory} gs ({setup}).1).0 in
     let saved = spillRun{index} {memory} file b sp regs separate readExit spills in
     (saved, exitChoice{index} (afterSaves{index} {memory} sp regs) file b
       ({regs}).1.0 saved.1 branches (ap (λ r. r.1.0) transfer))),
   (λ initial gs raw blocks regs small gsBound sep enough bound image slot stable.
     let sp = (dispatchFrame{index} {memory} gs ({setup}).1).0 in
     let preserved = tlsAcross{index} initial {before} {memory} b gs raw (16 * blocks - 64)
       {lo} {hi} separate slot (λ p outside. {keep_byte}) stable in
     let words = exitTls{index} initial {memory} b gs raw (16 * blocks - 64)
       fits gsBound sep small (omega only bound) preserved in
     let frame = dispatchStack{index} {memory} gs (b + sample{index}.imports) (normalized raw)
       (16 * blocks - 64) small gsBound (omega only enough) words.0 words.1 in
     let depth : sp + 448 ≡ 16 * blocks - 64 =
       ap (λ p. (dispatchFrame{index} {memory} gs p.1).0 + 448) base ∙ frame.1 in
     let layout = exitStack{index} blocks sp b sample{index}.size enough bound image depth in
     let space = layout.0 in
     let apart = layout.3 in
     let saved = spillRun{index} {memory} file b sp regs (omega only (space, apart)) readExit spills in
     {start_push}exit_push (afterSaves{index} {memory} sp regs) sp
       (b + {dispatch + 1619}) (b + {dispatch + 1626}) {word_address} (readWord 8 448 replacement)
       space layout.1 omega (omega only fits) (omega only (space, apart)) (saved.2 ∙ importWord){finish_push}),
   (λ gs. ap (λ p. (dispatchFrame{index} {memory} gs ({setup}).1).1 + p.1.1) decoded
     ∙ ap (λ p. (dispatchFrame{index} {memory} gs p.1).1 + {slot}) base ∙ address),
   omega, importWord, decoded, rw code refl{evidence}){where}{loaded}
"""
    )
