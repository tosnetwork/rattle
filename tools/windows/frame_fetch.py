# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Read the normal Baseline path in order, splitting at each stack write."""

from struct import unpack_from


def encoded_word(n):
    return [f"({n} / {256**i} % 256)" for i in range(4)]


def frame_blocks(data, index, call, main, get):
    def operand(pc):
        return encoded_word(unpack_from("<I", data, pc)[0])

    save = list(bytes.fromhex("48896c24f8"))
    guard = list(bytes.fromhex("488d6c24f8488d45b0493bc70f8c"))
    enter = list(bytes.fromhex("488be0"))
    spill = list(bytes.fromhex("488945e8"))
    restore = list(bytes.fromhex("488b45e8488d6508488b6d00c3"))
    # (memory generation, first RVA, expected encoding). RET reads the
    # stack without writing it, so two disjoint runs use generation 5.
    return [
        (0, call, [232, *operand(call + 1)]),
        (1, main, save),
        (2, main + 5, [*guard, *operand(main + 19), *enter, 232, *operand(main + 27)]),
        (3, get, save),
        (
            4,
            get + 5,
            [
                *guard,
                *operand(get + 19),
                *enter,
                184,
                *encoded_word(f"baselineImmediate{index}"),
                *spill,
            ],
        ),
        (5, get + 35, restore),
        (5, main + 31, [15, 182, 192, *spill]),
        (6, main + 38, restore),
    ]


def file_byte(data, pc):
    return data[pc]


def decoded_runs(data, index, call, main, get):
    def operand(pc):
        return unpack_from("<I", data, pc)[0]

    def guard(base):
        return [
            (5, "operation setBp"),
            (4, "operation candidateSp"),
            (3, "compareLimit"),
            (6, f"jumpLess {operand(base + 19)}"),
            (3, "operation setSp"),
        ]

    def relative(pc):
        return (5, f"operation (Relative Call {operand(pc + 1)})")

    restore = [
        (4, "operation reloadAx"),
        (4, "operation restoreSp"),
        (4, "operation restoreBp"),
        (1, "operation Ret"),
    ]
    return [
        [relative(call)],
        [(5, "operation saveBp")],
        [*guard(main), relative(main + 26)],
        [(5, "operation saveBp")],
        [
            *guard(get),
            (5, f"operation (MovAbs Rax baselineImmediate{index})"),
            (4, "operation spillAx"),
        ],
        restore,
        [(3, "operation extendAx"), (4, "operation spillAx")],
        restore,
    ]


def frame_fetch(data, index, call, main, get, trap):
    blocks = frame_blocks(data, index, call, main, get)
    rows = [
        (step, pc + i, byte) for step, pc, run in blocks for i, byte in enumerate(run)
    ]
    expected = (
        set(range(call, call + 5))
        | set(range(main, main + 51))
        | set(range(get, get + 48))
    )
    if len(rows) != 104 or {pc for _, pc, _ in rows} != expected:
        raise ValueError("incomplete Baseline instruction coverage")
    sep = "\n    × "
    inputs = sep.join(f"(file {pc} ≡ {file_byte(data, pc)})" for _, pc, _ in rows)
    outputs = sep.join(f"(m{k} (b + {pc}) ≡ {byte})" for k, pc, byte in rows)
    names = ", ".join(f"h{i}" for i in range(len(rows)))
    evidence = ",\n   ".join(
        f"read{k} {pc} omega omega ∙ h{i}" for i, (k, pc, _) in enumerate(rows)
    )
    # The same trap is reachable from both guards. Bind the actual file
    # bytes once and read them again after each frame's saved RBP.
    for j in range(3):
        inputs += sep + f"(file {trap + j} ≡ {file_byte(data, trap + j)})"
        names += f", trap{j}"
    decoded = ""
    runs = decoded_runs(data, index, call, main, get)
    for block, ((k, start, raw), ops) in enumerate(zip(blocks, runs, strict=True)):
        pc = start
        for width, op in ops:
            args = " ".join(f"(m{k} (b + {pc + j}))" for j in range(6))
            outputs += sep + f"(decodeFrame {args} ≡ ({width}, {op}))"
            first = next(i for i, (_, offset, _) in enumerate(rows) if offset == pc)
            facts = ", ".join(
                f"read{k} {pc + j} omega omega ∙ h{first + j}" for j in range(width)
            )
            decoded += f"  let op{pc} : decodeFrame {args} ≡ ({width}, {op}) = rw ({facts}) refl in\n"
            evidence += f",\n   op{pc}"
            # Each edge must end at the next fetch, including both RETs.
            target = pc + width
            if target == start + len(raw):
                target = blocks[block + 1][1] if block + 1 < len(blocks) else call + 5
            sp = "(s - 96)" if block == 5 else "s"
            depth = 88 if block == 2 else 184
            prior = depth - 88
            flag = f"(candidateBelow (s - {prior}) limit)"
            outputs += (
                sep
                + f"(frameNext (b + {pc}) {sp} m{k} {flag} (decodeFrame {args}) ≡ b + {target})"
            )
            if op == "operation Ret":
                proof = "nested" if block == 5 else "caller"
            elif op.startswith("jumpLess"):
                proof = (
                    f"rw (candidateBelow_ok s {prior} limit omega omega omega, "
                    f"guard_pass s {depth} limit omega omega) omega"
                )
            else:
                proof = "omega"
            evidence += (
                f",\n   ap (frameNext (b + {pc}) {sp} m{k} {flag}) op{pc} ∙ ({proof})"
            )
            if op.startswith("jumpLess"):
                # Vary the limit independently of normal-path room, keeping
                # the same stores and post-CALL pointer at the branch.
                step = f"frameNext (b + {pc}) (s - {prior}) m{k} (candidateBelow (s - {prior}) bound)"
                outputs += (
                    sep
                    + f"((bound : ℕ) → bound < 2 ^ 63 → s < bound + {depth}"
                    + f" → {step} (decodeFrame {args}) ≡ b + {trap})"
                )
                evidence += (
                    f",\n   (λ bound valid short. ap ({step}) op{pc} ∙ "
                    f"(rw (candidateBelow_ok s {prior} bound omega omega omega, "
                    f"guard_trap s {depth} bound omega valid omega short) omega))"
                )
                for j, byte in enumerate((0xCC, 0x0F, 0x0B)):
                    outputs += sep + f"(m{k} (b + {trap + j}) ≡ {byte})"
                    evidence += f",\n   read{k} {trap + j} omega omega ∙ trap{j}"
            pc += width
        if pc != start + len(raw):
            raise ValueError("Baseline instruction lengths changed")
    memory = ""
    keeps = ""
    layout = f"sample{index}"
    writes = [
        ("s", f"(b + {call + 5})"),
        ("(s - 8)", "bp"),
        ("(s - 96)", f"(b + {main + 31})"),
        ("(s - 104)", "(s - 8)"),
        ("(s - 128)", f"baselineImmediate{index}"),
        ("(s - 32)", "(readWord 8 (s - 128) m5 % 256)"),
    ]
    for k, (address, value) in enumerate(writes):
        args = f"8 {address} {value} m{k}"
        memory += f"  let m{k + 1} = stored {args} in\n"
        keeps += f"""  let read{k + 1} : (i : ℕ) → {layout}.text ≤ i → i < {layout}.writable
        → m{k + 1} (b + i) ≡ file i =
        λ i lo hi. (stored_writes {args}).keeps (b + i) omega ∙ read{k} i lo hi in
"""
    return f"""
abbrev frameFile{index} : (ℕ → ℕ) → Type 0
frameFile{index} file =
    {inputs}

abbrev frameFetched{index} : (ℕ → ℕ) → ℕ → ℕ → ℕ → ℕ → Type 0
frameFetched{index} m0 b s bp limit =
{memory}    (m6 ≡ stack_final m0 s bp (b + {call + 5}) (b + {main + 31}) baselineImmediate{index})
    × {outputs}

frameFetch{index} : (m0 file replacement : ℕ → ℕ) (b s bp limit : ℕ)
  → b + {layout}.size ≤ 2 ^ 47 → s + 8 ≤ 9223372036854775808 → limit + 184 ≤ s
  → (b + {layout}.size ≤ s - 184) ⊎ (s + 8 ≤ b)
  → ((i : ℕ) → {layout}.text ≤ i → i < {layout}.writable
     → m0 (b + i) ≡ resolve {layout} (load {layout} file 0) replacement i)
  → StackResult m0 s bp (b + {call + 5}) (b + {main + 31}) baselineImmediate{index}
  → frameFile{index} file → frameFetched{index} m0 b s bp limit
unfolding WindowsMapping.Frame.decodeFrame WindowsMapping.Frame.sign_extend
frameFetch{index} m0 file replacement b s bp limit fits low room separate mapped (_, _, nested, _, caller, _) ({names}) =
{memory}  let read0 : (i : ℕ) → {layout}.text ≤ i → i < {layout}.writable
        → m0 (b + i) ≡ file i =
        λ i lo hi. mapped i lo hi ∙ resolved_text {layout} file 0 replacement i lo hi in
{keeps}{decoded}  (refl, {evidence})
"""
