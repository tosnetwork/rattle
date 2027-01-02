# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Bind the argument sizing and encoding paths to the linked prestart block."""

from struct import unpack_from

# Hex strings denote fixed instructions. The prefix table holds single bytes.
# Other entries generate four
# little-endian bytes from the arithmetic used in the AnTT proof.
BLOCKS = (
    (353, ("488b4c245048634424404801c84883c00548c1e0034c89ed4829c54883e5f04889ef",)),
    # Write argc, argv, separator, environment, three zeros and the path.
    (
        387,
        (
            "48634424404889074883c70831f648634424404839c6730e498b0cf6e8",
            "(570 - 420)",
            "48ffc6ebe848c707000000004883c708488b4c2448488b7424504885f6741f48894c2460e8",
            "(570 - 461)",
            "488b4c24604883c102668379fe0075f548ffceebdc31c04889074889470848894710",
            "4d85f67416837c244000740f498b0e488d7c2470e8",
            "(570 - 520)",
            "eb0841c645000049ffc5",
        ),
    ),
    # Stack limit update, jump to linux_start, and convert calling encode.
    (
        530,
        (
            "498d85",
            "argHeadroom",
            "482500f0ffff4c29e0482d",
            "argGuard",
            "488943104889ec31c031c931d2e9",
            "(1537 - 570)",
            "4c892f4883c7084d89e84c8b4c2460e8",
            "(1345 - 590)",
            "4885c074044901c5c34883c408e9",
            "(1198 - 608)",
        ),
    ),
    # Count argv, the optional second path and then the environment.
    (
        946,
        (
            "48c74424680000000031f648634424404839c6730e498b0cf6e8",
            "(1331 - 976)",
            "48ffc6ebe8837c2440007408498b0ee8",
            "(1331 - 996)",
            "488b4c2448488b7424504885f6741f48894c2460e8",
            "(1331 - 1021)",
            "488b4c24604883c102668379fe0075f548ffceebdc",
        ),
    ),
    (
        1042,
        (
            "488b4424684805",
            "argBias",
            "4825",
            "(2 ^ 32 - 65536)",
            "b9",
            "argPage",
            "4839c8480f42c1",
        ),
    ),
    (
        1071,
        (
            "488b7424508b4c24404801ce488d34f5",
            "(8 * 5 + 15)",
            "4883e6f04881fe",
            "argPage",
            "770c483d",
            "argPage",
            "0f86",
            "(2 ^ 32 + 353 - 1116)",
        ),
    ),
    (
        1116,
        (
            "488dbc30",
            "string_start",
            "4c89e131d241b80080000041ff571085c0743731c94889fa",
        ),
    ),
    (
        1148,
        (
            "41b80030000041b90400000041ff57084885c0741d4989c44d8dac34",
            "string_start",
            "498d843c",
            "(2 ^ 32 - argSlack)",
            "4889442458e9",
            "(2 ^ 32 + 353 - 1198)",
        ),
    ),
    (1331, ("4531c0e8060000004801442470c3",)),
    (
        1345,
        (
            "31c00fb7114883c1024189d24181e2",
            "(65536 - 1024)",
            "4181fa",
            "argHigh",
            "7529",
            "440fb7114181ea",
            "argLow",
            "4181fa",
            "(1024 - 1)",
            "771581ea",
            "argHigh",
            "c1e20a428d9412",
            "argFour",
            "4883c102",
        ),
    ),
    (
        1414,
        (
            "41ba0100000081fa",
            "argTwo",
            "721941ffc281fa",
            "argThree",
            "720e41ffc281fa",
            "argFour",
            "720341ffc24c01d04d85c0743c4f8d1c104d39cb773c",
        ),
    ),
    (
        1470,
        (
            "41524183fa01741741ffca4189d34180e33f4180cb8047881c10c1ea06ebe3",
            "415a4c8d1d17000000430a5413ff4188104d01d085d20f854affffffc331c0c300",
            "argMark2",
            "argMark3",
            "argMark4",
        ),
    ),
)


def expected(parts):
    words = []
    for part in parts:
        if part.startswith("argMark"):
            words.append(part)
        elif part.startswith(("arg", "string_", "(")):
            words.extend(f"little {part} {i}" for i in range(4))
        else:
            words.extend(map(str, bytes.fromhex(part)))
    return words


def argument_claims(data, index, slots):
    entry = unpack_from("<I", data, 104)[0]
    iat = unpack_from("<I", data, 296)[0]
    for offset, function in (
        (0, "ExitProcess"),
        (8, "VirtualAlloc"),
        (16, "VirtualFree"),
        (80, "GetStdHandle"),
        (88, "WriteFile"),
    ):
        if slots.get(iat + offset) != ("kernel32.dll", function):
            raise ValueError("unexpected startup import")
    rows = []
    for start, parts in BLOCKS:
        want = expected(parts)
        got = data[entry + start : entry + start + len(want)]
        if len(got) != len(want):
            raise ValueError("truncated argument sizing block")
        name = f"argBytes{index}_{start}"
        rows.append(f"""
{name} : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, got))} ]
    [ {", ".join(want)} ]
{name} = refl
""")
    return (
        "".join(rows)
        + f"""
argFetch{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p)
  → (i : ℕ) → ((305 ≤ i) × (i < 608)) ⊎ (((936 ≤ i) × (i < 1331)) ⊎ ((1331 ≤ i) × (i < 1537)))
  → beforeArgs sample{index} p calls (p.base + ({entry} + i)) ≡ source.byte ({entry} + i)
argFetch{index} room source p d a enough calls i site =
  let kept = startKeeps room loadedImage{index} p sample{index} calls a enough refl in
  let loaded = loadEntry{index} room source p d a in
  kept ({entry} + i) omega (inl omega)
    ∙ (loaded.2 ({entry} + i) omega omega).0
    ∙ resolved_text sample{index} source.byte 0 (replacementAt p sample{index}.imports)
        ({entry} + i) omega omega
"""
        + table_claims(data, index, entry)
        + reader_claim(data, index, entry)
        + measure_claim(data, index, entry)
        + size_claim(data, index, entry)
        + grow_claim(data, index, entry)
        + failure_claim(data, index, entry)
        + width_claim(data, index, entry)
        + end_claim(data, index, entry)
        + scratch_claim(data, index, entry)
    )


# Offsets from PE entry, instruction lengths and expected sources.
# The C7 separator is the only supported immediate store.
TABLE_STORES = (
    (392, 3, "StoreAx", 0),
    (425, 7, None, 0),
    (484, 3, "StoreAx", 0),
    (487, 4, "StoreAx", 8),
    (491, 4, "StoreAx", 16),
    (570, 3, "Store13", 0),
)


def table_claims(data, index, entry):
    rows = []
    for offset, length, register, disp in TABLE_STORES:
        pc = entry + offset
        raw = data[pc : pc + length]
        if len(raw) != length:
            raise ValueError("truncated argument store")
        op = f"(tableReg {register} {disp})" if register else "tableZero"
        value = f"(s.register {register})" if register else "0"
        name = f"argStore{index}_{offset}"
        # A closed check must succeed independently of the load premises.
        literal = " ".join(map(str, raw.ljust(7, bytes(1))))
        params = " ".join(f"b{i}" for i in range(length))
        source = "".join(
            f"  → source.byte {pc + i} ≡ {byte}\n" for i, byte in enumerate(raw)
        )
        fetch = " ".join(
            [f"(s.bytes (p.base + {pc + i}))" for i in range(length)]
            + ["0"] * (7 - length)
        )
        proofs = ",\n      ".join(
            f"stable {i} omega ∙ loaded {offset + i} (inl (omega, omega)) ∙ b{i}"
            for i in range(length)
        )
        rows.append(f"""
{name}Decode : decodeTable {literal} ≡ some ({length}, {op})
{name}Decode = refl

{name} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → ((i : ℕ) → i < {length} → s.bytes (p.base + ({pc} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({pc} + i)))
{source}  → s.register StoreDi + {disp} + 8 ≤ 2 ^ 64
  → (decodeTable {fetch} ≡ some ({length}, {op}))
    × storeMatches {op} (p.base + {pc + length}) s (s.register StoreDi + {disp}) {value}
{name} room source p d a enough calls s stable {params} fits =
  let loaded = argFetch{index} room source p d a enough calls in
  (rw ({proofs}) {name}Decode,
    storeMatchesModel {op} (p.base + {pc + length}) s fits)
""")
        if offset in (392, 425, 570):
            rows.append(
                advance_claim(data, index, entry, offset, length, op, value, fetch)
            )
    return (
        "".join(rows)
        + tail_claim(data, index, entry)
        + clear_claim(data, index, entry)
        + placed_claim(data, index, entry)
        + convert_claim(data, index, entry)
    )


def tail_claim(data, index, entry):
    """Connect the contiguous tail stores to a single initial code span."""
    pc = entry + 484
    source = "".join(f"  → source.byte {pc + i} ≡ {data[pc + i]}\n" for i in range(11))
    params = " ".join(f"b{i}" for i in range(11))
    decodes = []
    for start, length in ((0, 3), (3, 4), (7, 4)):
        addr = f"p.base + {pc}" + (f" + {start}" if start else "")
        proofs = []
        for j in range(length):
            i = start + j
            q = addr + (f" + {j}" if j else "")
            proofs.append(f"byte ({q}) {484 + i} omega omega omega ∙ b{i}")
        rewrites = ",\n      ".join(proofs)
        decodes.append(f"(rw ({rewrites}) argStore{index}_{484 + start}Decode)")
    first, second, third = decodes
    return f"""
argTail{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → ((q : ℕ) → p.base + {pc} ≤ q → q < p.base + {pc + 11}
      → s.bytes q ≡ beforeArgs sample{index} p calls q)
{source}  → s.register StoreAx ≡ 0 → s.register StoreDi + 24 ≤ 2 ^ 64
  → (p.base + {pc} + 11 ≤ s.register StoreDi) ⊎ (s.register StoreDi + 24 ≤ p.base + {pc})
  → tailTrace s (p.base + {pc})
argTail{index} room source p d a enough calls s stable {params} cleared fits apart =
  let loaded = argFetch{index} room source p d a enough calls in
  let byte : (q i : ℕ) → 484 ≤ i → i < 495 → q ≡ p.base + ({entry} + i)
        → s.bytes q ≡ source.byte ({entry} + i) =
    λ q i lo hi loc. stable q omega omega
      ∙ ap (beforeArgs sample{index} p calls) loc ∙ loaded i (inl (omega, omega)) in
  tailRun s (p.base + {pc}) cleared fits apart
    {first}
    {second}
    {third}
"""


def clear_claim(data, index, entry):
    """Derive the zero used by the three MOVs from the preceding XOR."""
    pc = entry + 482
    source = "".join(f"  → source.byte {pc + i} ≡ {data[pc + i]}\n" for i in range(13))
    params = " ".join(f"b{i}" for i in range(13))
    stores = " ".join(f"b{i}" for i in range(2, 13))
    return f"""
argClear{index}Decode : decodeClear {data[pc]} {data[pc + 1]} ≡ some 2
argClear{index}Decode = refl

argClear{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → ((q : ℕ) → p.base + {pc} ≤ q → q < p.base + {pc + 13}
      → s.bytes q ≡ beforeArgs sample{index} p calls q)
{source}  → s.register StoreDi + 24 ≤ 2 ^ 64
  → (p.base + {pc + 2} + 11 ≤ s.register StoreDi) ⊎ (s.register StoreDi + 24 ≤ p.base + {pc + 2})
  → (decodeClear (s.bytes (p.base + {pc})) (s.bytes (p.base + {pc + 1})) ≡ some 2)
    × (p.base + {pc} + 2 ≡ p.base + {pc + 2})
    × tailTrace (clearEax s) (p.base + {pc + 2})
argClear{index} room source p d a enough calls s stable {params} fits apart =
  let loaded = argFetch{index} room source p d a enough calls in
  let op = stable (p.base + {pc}) omega omega ∙ loaded 482 (inl (omega, omega)) ∙ b0 in
  let modrm = stable (p.base + {pc + 1}) omega omega ∙ loaded 483 (inl (omega, omega)) ∙ b1 in
  (rw (op, modrm) argClear{index}Decode, omega,
    argTail{index} room source p d a enough calls (clearEax s)
      (λ q lo hi. stable q omega hi) {stores} (clearResult s) fits apart)
"""


def placed_claim(data, index, entry):
    """Instantiate the linked trace with the allocation and cursor models."""
    pc = entry + 482
    source = "".join(f"  → source.byte {pc + i} ≡ {data[pc + i]}\n" for i in range(13))
    params = " ".join(f"b{i}" for i in range(13))
    return f"""
argPlaced{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → ((q : ℕ) → p.base + {pc} ≤ q → q < p.base + {pc + 13}
      → s.bytes q ≡ beforeArgs sample{index} p calls q)
{source}  → (args env : ArgStrings) (base : ℕ) (mem : ℕ → ℕ) (writable : ℕ → Bool)
  → let n = argEntries args + argEntries env in
    let size = argBudget args env in
    let first = argFirst base n size in
    let table = argTable first n in
    base % 16 ≡ 0 → base + argTotal n size ≤ 2 ^ 64
    → ((q : ℕ) → base ≤ q → q < base + argTotal n size → writable q ≡ true)
    → (p.base + sample{index}.size ≤ base) ⊎ (base + argTotal n size ≤ p.base)
    → s.register StoreDi ≡ walkDi env (nextDi (walkDi args (nextDi table)))
    → ((q : ℕ) → argPrior args env table first q
        → s.bytes q ≡ argBeforeTail args env table first mem q)
    → ((i : ℕ) → i < 24 → writable (s.register StoreDi + i) ≡ true)
      × tailTrace (clearEax s) (p.base + {pc + 2})
      × argTableContents args env table first
          (argWrite (argPath args) (first + argSum args + argSum env)
            (tailMemory s (p.base + {pc + 2})) argPayload)
argPlaced{index} room source p d a enough calls s stable {params}
    args env base mem writable aligned fits access apart cursor prior =
  let n = argEntries args + argEntries env in
  let size = argBudget args env in
  let first = argFirst base n size in
  let table = argTable first n in
  let place = argPlacement base n size aligned fits in
  let space = place.2 in
  let end = cursor ∙ walkCursor args env table (omega only (space, place.4, fits)) in
  let bounds = argTailRoom args env base writable s aligned fits access end in
  let code : {pc + 13} ≤ sample{index}.size = omega in
  let run = argClear{index} room source p d a enough calls s stable {params}
    (omega only (fits, bounds.2, bounds.3))
    (omega only (apart, code, bounds.1, bounds.2, bounds.3)) in
  (bounds.4, run.2, argExecuted args env table first mem s (p.base + {pc + 2})
    space (omega only (bounds.3, fits)) bounds.0 prior run.2)
"""


def advance_claim(data, index, entry, offset, length, op, value, fetch):
    """Fetch ADD from the memory produced by its immediately preceding MOV."""
    pc = entry + offset
    add = pc + length
    raw = data[pc : add + 4]
    if len(raw) != length + 4:
        raise ValueError("truncated argument cursor advance")
    name = f"argAdvance{index}_{offset}"
    source = "".join(f"  → source.byte {pc + i} ≡ {b}\n" for i, b in enumerate(raw))
    params = " ".join(f"b{i}" for i in range(len(raw)))
    mov = " ".join(f"b{i}" for i in range(length))
    literal = " ".join(map(str, raw[length:]))
    reads = " ".join(f"(mid.bytes (p.base + {add + i}))" for i in range(4))
    proofs = ",\n      ".join(
        f"kept (p.base + {pc + i}) omega omega ∙ stable {i} omega"
        f" ∙ loaded {offset + i} (inl (omega, omega)) ∙ b{i}"
        for i in range(length, length + 4)
    )
    return f"""
{name}Decode : decodeAdvance {literal} ≡ some 4
{name}Decode = refl

{name} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → ((i : ℕ) → i < {length + 4} → s.bytes (p.base + ({pc} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({pc} + i)))
{source}  → s.register StoreDi + 8 < 2 ^ 64
  → (p.base + {add + 4} ≤ s.register StoreDi) ⊎ (s.register StoreDi + 8 ≤ p.base + {add})
  → let mid = tableStep {op} (p.base + {add}) s in
    (decodeTable {fetch} ≡ some ({length}, {op}))
    × (tableNext {op} (p.base + {add}) s ≡ p.base + {add})
    × (decodeAdvance {reads} ≡ some 4)
    × (p.base + {add} + 4 ≡ p.base + {add + 4})
    × advanced s (advanceDi mid) {value}
{name} room source p d a enough calls s stable {params} fits apart =
  let loaded = argFetch{index} room source p d a enough calls in
  let store = argStore{index}_{offset} room source p d a enough calls s
    (λ i valid. stable i omega) {mov} omega in
  let mid = tableStep {op} (p.base + {add}) s in
  let kept : (q : ℕ) → p.base + {add} ≤ q → q < p.base + {add + 4} → mid.bytes q ≡ s.bytes q =
    λ q lo hi. store.1.2 q ∙ put8_outside s.bytes (s.register StoreDi + 0) (little {value}) q omega in
  (store.0, store.1.0, rw ({proofs}) {name}Decode, omega,
    advanceResult {op} (p.base + {add}) {value} s store.1 fits)
"""


def convert_claim(data, index, entry):
    """Bind both outcomes of the convert suffix to unchanged linked code."""
    pc = entry + 590
    raw = data[pc : pc + 18]
    if len(raw) != 18:
        raise ValueError("truncated convert suffix")
    signature = expected(("4885c074044901c5c34883c408e9", "(1198 - 608)"))
    source = "".join(f"  → source.byte {pc + i} ≡ {b}\n" for i, b in enumerate(raw))
    params = " ".join(f"b{i}" for i in range(18))
    reads = ", ".join(f"s.bytes (p.base + {pc + i})" for i in range(18))
    proofs = ",\n      ".join(
        f"stable {i} omega ∙ loaded {590 + i} (inl (omega, omega)) ∙ b{i}"
        for i in range(18)
    )
    return f"""
argConvert{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw))} ]
    [ {", ".join(signature)} ]
argConvert{index}Code = refl

argConvert{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → ((i : ℕ) → i < 18 → s.bytes (p.base + ({pc} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({pc} + i)))
{source}  → (cs : List ArgPoint) (limit : ℕ)
  → s.register StoreAx ≡ convertCount cs (s.register Store13) limit
  → limit < 2 ^ 64 → s.register StoreSp + 8 < 2 ^ 64
  → p.base + {entry + 1198} < 2 ^ 47
  → (◌≡◌ {{A = List ℕ}} [ {reads} ] [ {", ".join(signature)} ])
    × convertOutcome cs s limit (p.base + {pc}) (p.base + {entry + 1198})
argConvert{index} room source p d a enough calls s stable {params} cs limit count fits stack user =
  let loaded = argFetch{index} room source p d a enough calls in
  (rw ({proofs}) argConvert{index}Code,
    convertRun cs s limit (p.base + {pc}) (p.base + {entry + 1198}) count fits stack omega user)

argLoop{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → ((i : ℕ) → i < 18 → s.bytes (p.base + ({pc} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({pc} + i)))
{source}  → (span : ArgSpan s.bytes) (limit : ℕ)
  → 0 < s.register Store13 → s.register Store13 ≤ limit → limit + 4 < 2 ^ 64
  → s.register StoreSp + 8 < 2 ^ 64 → p.base + {entry + 1198} < 2 ^ 47
  → (p.base + {pc + 18} ≤ s.register Store13) ⊎ (limit ≤ p.base + {pc})
  → (s.register StoreSp + 8 ≤ s.register Store13) ⊎ (limit ≤ s.register StoreSp)
  → (span.end ≤ s.register Store13) ⊎ (limit ≤ span.start)
  → let cs = argDecode span.units in
    let after = encodeState cs s limit in
    (◌≡◌ {{A = List ℕ}} [ {reads.replace("s.bytes", "after.bytes")} ] [ {", ".join(signature)} ])
    × (readWord 8 (s.register StoreSp) after.bytes ≡ readWord 8 (s.register StoreSp) s.bytes)
    × (s.register Store13 + argMeasure cs ≤ limit → argSpells cs (s.register Store13) after.bytes)
    × argReads cs after.bytes span.start span.end
    × convertOutcome cs after limit (p.base + {pc}) (p.base + {entry + 1198})
argLoop{index} room source p d a enough calls s stable {params} span limit pos lo high stack user code saved input =
  let cs = argDecode span.units in
  let after = encodeState cs s limit in
  let kept = encodeOutside cs (s.register Store13) limit 0 s.bytes in
  let run = argConvert{index} room source p d a enough calls after
    (λ i valid. kept (p.base + ({pc} + i)) lo high omega ∙ stable i valid)
    {params} cs limit (encodeCount cs (s.register Store13) limit s.bytes lo high) omega stack user in
  (run.0, encodeSaved cs s limit lo high saved, encodeSuccessBytes cs s limit high,
    encodeReads s span limit lo high input, run.1)
"""


def width_claim(data, index, entry):
    """Use the loaded bytes from MOV R10D through the unsigned capacity branch."""
    pc = entry + 1414
    raw = data[pc : pc + 56]
    if len(raw) != 56:
        raise ValueError("truncated encoder width sequence")
    source = "".join(f"  → source.byte {pc + i} ≡ {b}\n" for i, b in enumerate(raw))
    params = " ".join(f"b{i}" for i in range(56))
    reads = ", ".join(f"later (p.base + {pc + i})" for i in range(56))
    proofs = ",\n      ".join(
        f"kept (p.base + {pc + i}) omega ∙ stable {i} omega"
        f" ∙ loaded {1414 + i} (inr (inr (omega, omega))) ∙ b{i}"
        for i in range(56)
    )
    return f"""
argWidth{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw))} ] widthCode
argWidth{index}Code = refl

argWidth{index}Step : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (mem : ℕ → ℕ)
  → ((i : ℕ) → i < 56 → mem (p.base + ({pc} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({pc} + i)))
{source}  → (cs : List ArgPoint) (dst limit : ℕ)
  → 0 < dst → dst ≤ limit → limit + 4 < 2 ^ 64
  → (p.base + {pc + 56} ≤ dst) ⊎ (limit ≤ p.base + {pc})
  → widthTrace (λ later. [ {reads} ]) cs dst limit 0 mem
    × ((encodeLoop cs dst limit 0 mem).0 ≡ convertCount cs dst limit)
argWidth{index}Step room source p d a enough calls mem stable {params} cs dst limit pos lo high apart =
  let loaded = argFetch{index} room source p d a enough calls in
  (widthRepeat (λ later. [ {reads} ]) cs dst limit 0 mem pos omega lo high
    (λ later kept. rw ({proofs}) argWidth{index}Code),
    encodeCount cs dst limit mem lo high)
"""


def end_claim(data, index, entry):
    """Fetch the encoder back edge and both returns after modeled output writes."""
    call = entry + 585
    instr = data[call : call + 5]
    if len(instr) != 5:
        raise ValueError("truncated encoder call")
    call_source = "".join(
        f"  → source.byte {call + i} ≡ {b}\n" for i, b in enumerate(instr)
    )
    call_reads = ", ".join(f"prior.bytes (p.base + {call + i})" for i in range(5))
    call_proofs = ",\n      ".join(
        f"atCall {i} omega ∙ loaded {585 + i} (inl (omega, omega)) ∙ c{i}"
        for i in range(5)
    )
    pc = entry + 1521
    raw = data[pc : pc + 12]
    if len(raw) != 12:
        raise ValueError("truncated encoder return sequence")
    source = "".join(f"  → source.byte {pc + i} ≡ {b}\n" for i, b in enumerate(raw))
    params = " ".join(f"b{i}" for i in range(12))
    reads = ", ".join(f"after (p.base + {pc + i})" for i in range(12))
    proofs = ",\n      ".join(
        f"kept (p.base + {pc + i}) omega omega ∙ stable {i} omega"
        f" ∙ loaded {1521 + i} (inr (inr (omega, omega))) ∙ b{i}"
        for i in range(12)
    )
    return f"""
argCall{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, instr))} ] [ 232, 243, 2, 0, 0 ]
argCall{index}Code = refl

argEnd{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw))} ] encodeEndCode
argEnd{index}Code = refl

argEnd{index}Paths : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (prior : StoreCore)
  → ((i : ℕ) → i < 5 → prior.bytes (p.base + ({call} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({call} + i)))
{call_source}  → 16 ≤ prior.register StoreSp → prior.register StoreSp + 8 < 2 ^ 64
  → (p.base + {pc + 12} ≤ prior.register StoreSp - 16) ⊎ (prior.register StoreSp ≤ p.base + {pc})
  → ((i : ℕ) → i < 12 → prior.bytes (p.base + ({pc} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({pc} + i)))
{source}  → (cs : List ArgPoint) (limit : ℕ)
  → 0 < prior.register Store13 → prior.register Store13 ≤ limit → limit + 4 < 2 ^ 64
  → (p.base + {pc + 12} ≤ prior.register Store13) ⊎ (limit ≤ p.base + {pc})
  → p.base + {entry} + 1532 < 2 ^ 47
  → (prior.register StoreSp + 8 ≤ prior.register Store13) ⊎ (limit ≤ prior.register StoreSp - 16)
  → let s = encoderEnter prior (p.base + {entry}) in
    let after = (scratchState cs s limit).bytes in
    (◌≡◌ {{A = List ℕ}} [ {call_reads} ] [ 232, 243, 2, 0, 0 ])
    × encoderCalls prior (p.base + {entry})
    × (readWord 8 (prior.register StoreSp) s.bytes ≡ readWord 8 (prior.register StoreSp) prior.bytes)
    × encodeEndPaths [ {reads} ]
    × (after (encodeRetSite cs (s.register Store13) limit (p.base + {entry})) ≡ 0xc3)
    × encodeToConvert cs s limit (p.base + {entry})
argEnd{index}Paths room source p d a enough calls prior atCall c0 c1 c2 c3 c4 space stack disjoint before {params} cs limit pos lo high apart user slots =
  let s = encoderEnter prior (p.base + {entry}) in
  let push = encodePush prior (p.base + {entry}) omega user in
  let sp : s.register StoreSp ≡ prior.register StoreSp - 8 = refl in
  let reg : s.register Store13 ≡ prior.register Store13 = refl in
  let stable : (i : ℕ) → i < 12 → s.bytes (p.base + ({pc} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({pc} + i)) =
    λ i valid. push.3 (p.base + ({pc} + i)) omega ∙ before i valid in
  let dst = s.register Store13 in
  let loaded = argFetch{index} room source p d a enough calls in
  let kept = scratchOutside cs s limit omega lo high omega in
  let after = (scratchState cs s limit).bytes in
  let addr1529 : p.base + {entry} + 1529 ≡ p.base + {pc + 8} = omega in
  let addr1532 : p.base + {entry} + 1532 ≡ p.base + {pc + 11} = omega in
  let ok = kept (p.base + {pc + 8}) omega omega ∙ stable 8 omega
    ∙ loaded 1529 (inr (inr (omega, omega))) ∙ b8 in
  let bad = kept (p.base + {pc + 11}) omega omega ∙ stable 11 omega
    ∙ loaded 1532 (inr (inr (omega, omega))) ∙ b11 in
  (rw ({call_proofs}) argCall{index}Code, push.0, push.2,
    encodeEnd [ {reads} ] (rw ({proofs}) argEnd{index}Code),
    encodeRetByte after (p.base + {entry}) cs dst limit
      (ap after addr1529 ∙ ok)
      (ap after addr1532 ∙ bad),
    encodeToCaller cs s limit (p.base + {entry}) omega lo high omega user omega push.1)
"""


def scratch_claim(data, index, entry):
    """Bind the write-mode instruction template and the separate prefix table."""
    offsets = [*range(1470, 1521), *range(1533, 1537)]
    if entry + offsets[-1] >= len(data):
        raise ValueError("truncated encoder write sequence")
    raw = [data[entry + i] for i in offsets]
    source = "".join(
        f"  → source.byte {entry + i} ≡ {b}\n"
        for i, b in zip(offsets, raw, strict=True)
    )
    params = " ".join(f"b{i}" for i in offsets)
    initial = ", ".join(f"mem (p.base + {entry + i})" for i in offsets)
    reads = ", ".join(f"after (p.base + {entry + i})" for i in offsets)
    fetch = ",\n      ".join(
        f"stable {i} omega omega ∙ loaded {i} (inr (inr (omega, omega))) ∙ b{i}"
        for i in offsets
    )
    proofs = ",\n      ".join(
        f"run.3 (p.base + {entry + i}) omega omega ∙ stable {i} omega omega"
        f" ∙ loaded {i} (inr (inr (omega, omega))) ∙ b{i}"
        for i in offsets
    )
    return f"""
argScratch{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw))} ] scratchCode
argScratch{index}Code = refl

argScratch{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (mem : ℕ → ℕ)
  → ((i : ℕ) → 1470 ≤ i → i < 1537 → mem (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)))
{source}  → (sp dst limit v : ℕ)
  → 8 ≤ sp → 0 < dst → dst + argWidth v ≤ limit → limit < 2 ^ 64 → v < 1114112
  → (sp ≤ dst) ⊎ (limit ≤ sp - 8)
  → (p.base + {entry + 1537} ≤ sp - 8) ⊎ (sp ≤ p.base + {entry + 1470})
  → (p.base + {entry + 1537} ≤ dst) ⊎ (limit ≤ p.base + {entry + 1470})
  → let w = argWidth v in
    let code = [ {initial} ] in
    let mid = scratchMid sp dst w (bitsPayload code v) mem in
    let after = scratchAfter sp dst w (bitsPayload code v) mem in
    (◌≡◌ {{A = List ℕ}} [ {reads} ] scratchCode)
    × (bitsBytes code v ≡ argExpected v)
    × (readWord 8 (sp - 8) mid ≡ w)
    × (sp - 8 + 8 ≡ sp)
    × ((i : ℕ) → i < w → after (dst + i) ≡ argPayload v i)
    × ((q : ℕ) → (q < dst) ⊎ (dst + w ≤ q)
        → (q < sp - 8) ⊎ (sp ≤ q) → after q ≡ mem q)
argScratch{index} room source p d a enough calls mem stable {params}
    sp dst limit v space pos fits high bounded separate slot output =
  let loaded = argFetch{index} room source p d a enough calls in
  let code = [ {initial} ] in
  let fixed : code ≡ scratchCode = rw ({fetch}) argScratch{index}Code in
  let run = scratchResult sp dst (argWidth v) (bitsPayload code v) mem space
    (scratchPositive v) (encodeWidth v) omega in
  (rw ({proofs}) argScratch{index}Code, bitsExpected code v fixed bounded,
    run.0, run.1, λ i valid. run.2 i valid ∙ ap (λ byte. byte i) (bitsPayloadEq code v fixed bounded),
    run.3)
"""


def linked_blocks(data, index, entry, blocks, prefix, frame):
    closed, source, params, checks, terms = [], [], [], [], []
    emitted = set()
    for start, length, template, phase, keep in blocks:
        raw = data[entry + start : entry + start + length]
        if len(raw) != length:
            raise ValueError("truncated startup block")
        name = f"{prefix}{index}_{start}"
        if start not in emitted:
            emitted.add(start)
            closed.append(f"""
{name} : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw))} ] {template}
{name} = refl
""")
        reads, proofs = [], []
        for i, value in enumerate(raw, start):
            if f"g{i}" not in params:
                params.append(f"g{i}")
                source.append(f"  → source.byte {entry + i} ≡ {value}\n")
            reads.append(f"{phase} (p.base + {entry + i})")
            preserved = f"{keep} {i} omega omega ∙ " if keep else ""
            if phase == "written":
                preserved = f"{frame} (p.base + {entry + i}) omega ∙ " + preserved
            proofs.append(
                preserved
                + f"stable {i} omega omega ∙ loaded {i} (inr (inl (omega, omega))) ∙ g{i}"
            )
        checks.append(f"(◌≡◌ {{A = List ℕ}} [ {', '.join(reads)} ] {template})")
        terms.append("rw (" + ",\n      ".join(proofs) + f") {name}")
    return closed, source, params, checks, terms


def grow_claim(data, index, entry):
    """Bind the release request and both post-call branches to the linked image."""
    blocks = (
        (1116, 23, "growFreeCode", "mem", ""),
        (1139, 4, "growCheckCode", "released", "check"),
        (1143, 21, "growAllocCode", "released", "setup"),
        (1164, 5, "growResultCode", "allocated", "result"),
        (1169, 24, "growReadyCode", "allocated", "ready"),
        (1193, 5, "growJumpCode", "written", "ready"),
    )
    closed, source, params, checks, terms = linked_blocks(
        data, index, entry, blocks, "argGrow", "place.5"
    )
    return (
        "".join(closed)
        + f"""
argGrow{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p)
{"".join(source)}  → (mem : ℕ → ℕ) (sp argc envc total reply : ℕ)
  → ((i : ℕ) → 1116 ≤ i → i < 1198 → mem (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)))
  → argc < 2 ^ 31 → envc < 2 ^ 47 → total < 2 ^ 50
  → sizeResult mem sp argc envc total → argSmall (envc + argc) total ≡ false
  → let ptrs = sizeTable sizeCode (readWord 4 (sp + 64) mem) (readWord 8 (sp + 80) mem) in
    let strings = sizeStrings sizeCode (readWord 8 (sp + 104) mem) in
    (sizeTarget sizeCode ptrs strings ≡ 1116)
      × {checks[0]}
      × growEffect (envc + argc) total ptrs strings calls.ptr reply
      × ((released : ℕ → ℕ)
        → ((i : ℕ) → 1139 ≤ i → i < 1143 → released (p.base + ({entry} + i)) ≡ mem (p.base + ({entry} + i)))
        → {checks[1]}
          × (0 < reply % 2 ^ 32
            → ((i : ℕ) → 1143 ≤ i → i < 1164 → released (p.base + ({entry} + i)) ≡ mem (p.base + ({entry} + i)))
            → {checks[2]}
              × ((allocated : ℕ → ℕ)
                → ((i : ℕ) → 1164 ≤ i → i < 1169 → allocated (p.base + ({entry} + i)) ≡ mem (p.base + ({entry} + i)))
                → {checks[3]}
                  × ((base : ℕ) → 0 < base → base % 16 ≡ 0
                    → base + argTotal (envc + argc) total ≤ 2 ^ 64
                    → sp + 96 ≤ 2 ^ 64
                    → (p.base + {entry + 1198} ≤ sp + 88) ⊎ (sp + 96 ≤ p.base + {entry + 1193})
                    → ((i : ℕ) → 1169 ≤ i → i < 1198 → allocated (p.base + ({entry} + i)) ≡ mem (p.base + ({entry} + i)))
                    → let bytes = growLength ptrs strings in
                      let written = growWrite allocated sp base bytes in
                      (growNext reply base ≡ 1169)
                        × {checks[4]}
                        × growPlacement allocated sp base (envc + argc) total ptrs bytes
                        × {checks[5]}))))
argGrow{index} room source p d a enough calls {" ".join(params)} mem sp argc envc total reply stable ac ec limit sizes large =
  let loaded = argFetch{index} room source p d a enough calls in
  let ptrs = sizeTable sizeCode (readWord 4 (sp + 64) mem) (readWord 8 (sp + 80) mem) in
  let strings = sizeStrings sizeCode (readWord 8 (sp + 104) mem) in
  let effect = growRun argc envc total ptrs strings calls.ptr reply ac ec limit sizes.4 sizes.3 large in
  (sizes.5 ∙ rw large refl, {terms[0]}, effect,
    λ released check. ({terms[1]},
      λ ok setup. ({terms[2]}, λ allocated result. ({terms[3]},
        λ base pos aligned fits high apart ready.
          let place = growPlace allocated sp base (envc + argc) total ptrs (growLength ptrs strings)
            high aligned fits large sizes.4 effect.0 in
          ((effect.5 ok).2 base pos, {terms[4]}, place, {terms[5]})))))
"""
    )


def size_claim(data, index, entry):
    """Fetch the two allocation guards from memory after all measurements."""
    pc = entry + 1042
    raw = data[pc : pc + 74]
    if len(raw) != 74:
        raise ValueError("truncated allocation decision")
    source = "".join(f"  → source.byte {pc + i} ≡ {v}\n" for i, v in enumerate(raw))
    params = " ".join(f"b{i}" for i in range(74))
    reads = ", ".join(f"final (p.base + {pc + i})" for i in range(74))
    proofs = ",\n      ".join(
        f"pass.1 (p.base + {pc + i}) omega ∙ stable {1042 + i} omega omega"
        f" ∙ loaded {1042 + i} (inr (inl (omega, omega))) ∙ b{i}"
        for i in range(74)
    )
    return f"""
argSize{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw))} ] sizeCode
argSize{index}Code = refl

argSize{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → (argv env : List (ArgSpan (envSave s (p.base + {entry})).bytes))
{source}  → let entry = p.base + {entry} in
    let sp = s.register StoreSp in
    let saved = envSave s entry in
    let args = argDecodeAll saved.bytes argv in
    let vars = argDecodeAll saved.bytes env in
    let cursors = measureCursors saved.bytes env in
    let done = envFinish saved entry (argEntries vars) in
    let final = measurePass entry sp cursors args vars done.bytes in
    ((i : ℕ) → 1042 ≤ i → i < 1116 → done.bytes (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)))
    → (entry + 1116 ≤ sp - 16) ⊎ (sp + 112 ≤ entry + 1042)
    → 16 ≤ sp → sp + 112 ≤ 2 ^ 64 → entry + 1532 < 2 ^ 47
    → s.register StoreAx < 2 ^ 64 → readWord 4 (sp + 64) saved.bytes ≡ argEntries args
    → argEntries args < 2 ^ 31 → argEntries vars < 2 ^ 47 → argBudget args vars < 2 ^ 50
    → (◌≡◌ {{A = List ℕ}} [ {reads} ] sizeCode)
      × sizeResult final sp (argEntries args) (argEntries vars) (argBudget args vars)
argSize{index} room source p d a enough calls s argv env {params} stable apart low high user fits count ac ec budget =
  let loaded = argFetch{index} room source p d a enough calls in
  let entry = p.base + {entry} in
  let sp = s.register StoreSp in
  let saved = envSave s entry in
  let args = argDecodeAll saved.bytes argv in
  let vars = argDecodeAll saved.bytes env in
  let done = envFinish saved entry (argEntries vars) in
  let frame = envFrame s entry (argEntries vars) omega fits omega in
  let argc = load_cong 4 (sp + 64) (sp + 64) saved.bytes done.bytes
    (λ i ok. ap (◌% 256) (frame.2 (sp + 64 + i) omega)) ∙ count in
  let pass = sizePass entry sp (measureCursors saved.bytes env) args vars done.bytes
    low high user argc frame.1 ac ec budget in
  (rw ({proofs}) argSize{index}Code, pass.0)
"""


def measure_claim(data, index, entry):
    """Check each measure call, both pushes and the fetches through both returns."""
    sites = {971: "measureArg", 991: "measurePath", 1016: "measureEnv"}
    preparation = {
        967: (4, "[ 0x49, 0x8b, 0x0c, 0xf6 ]"),
        988: (3, "[ 0x49, 0x8b, 0x0e ]"),
        1011: (5, "[ 0x48, 0x89, 0x4c, 0x24, 96 ]"),
    }
    resume = {1006: (5, "envGateCode"), 1021: (21, "envCode")}
    blocks = (
        *((start, *block) for start, block in resume.items()),
        *((start, *block) for start, block in preparation.items()),
        *(
            (
                start,
                5,
                "[ 232, "
                + ", ".join(f"little (measureDisp {site}) {i}" for i in range(4))
                + " ]",
            )
            for start, site in sites.items()
        ),
        (1331, 8, "[ 0x45, 0x31, 0xc0, 0xe8, 6, 0, 0, 0 ]"),
        (1345, 2, "[ 0x31, 0xc0 ]"),
        (1347, 67, "readerCode"),
        (1414, 56, "widthCode"),
        (1521, 12, "encodeEndCode"),
        (1339, 5, "[ 0x48, 1, 0x44, 0x24, 112 ]"),
    )
    closed, claims, terms, premises, params = [], [], [], [], []
    for start, size, template in blocks:
        offsets = range(start, start + size)
        raw = data[entry + start : entry + start + size]
        if len(raw) != size:
            raise ValueError("truncated measure call")
        name = f"argMeasure{index}_{start}"
        closed.append(f"""
{name} : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw))} ] {template}
{name} = refl
""")
        if start in sites:
            closed.append(f"""
{name}Next : measureBack {sites[start]} ≡ {start + size}
{name}Next = refl
""")
        if start == 1006:
            gate = ", ".join(f"prior.bytes (p.base + {entry + i})" for i in offsets)
            before = ",\n      ".join(
                f"stable {i} (inl (omega, omega)) ∙ loaded {i} (inr (inl (omega, omega))) ∙ m{i}"
                for i in offsets
            )
            claims.append(f"      × (◌≡◌ {{A = List ℕ}} [ {gate} ] envGateCode)")
            terms.append(f"    rw ({before}) {name}")
        reads, proofs = [], []
        for i in offsets:
            q = f"(p.base + {entry + i})"
            params.append(f"m{i}")
            premises.append(f"  → source.byte {entry + i} ≡ {data[entry + i]}\n")
            if start in resume:
                reads.append(f"returned.bytes {q}")
                proofs.append(
                    f"outside {q} omega ∙ stable {i} (inl (omega, omega)) ∙ loaded {i} (inr (inl (omega, omega))) ∙ m{i}"
                )
                continue
            if start in preparation or start in sites:
                phase = "prior" if start in preparation else "caller"
                reads.append(f"{phase}.bytes {q}")
                keep = "" if start in preparation else f"kept {q} omega ∙ "
                proofs.append(
                    keep
                    + f"stable {i} (inl (omega, omega)) ∙ loaded {i} (inr (inl (omega, omega))) ∙ m{i}"
                )
                continue
            phase = "s" if start == 1331 else "after" if start == 1339 else "inner"
            reads.append(f"{phase}.bytes {q}")
            keep = "" if start == 1331 else f"trace.9 {q} omega ∙ "
            proofs.append(
                keep
                + f"same {i} omega omega ∙ loaded {i} (inr (inr (omega, omega))) ∙ m{i}"
            )
        claims.append(f"      × (◌≡◌ {{A = List ℕ}} [ {', '.join(reads)} ] {template})")
        terms.append("    rw (" + ",\n      ".join(proofs) + f") {name}")
    ret = entry + 1344
    checks = "\n".join(claims)
    evidence = ",\n".join(terms)
    return (
        "".join(closed)
        + f"""
argMeasureRun{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (site : MeasureSite) (prior : StoreCore)
  → ((i : ℕ) → ((967 ≤ i) × (i < 1042)) ⊎ ((1331 ≤ i) × (i < 1533)) → prior.bytes (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)))
{"".join(premises)}  → source.byte {ret} ≡ {data[ret]}
  → (src : ArgSpan prior.bytes)
  → (frame : 16 ≤ prior.register StoreSp) → (above : prior.register StoreSp + 112 ≤ 2 ^ 64)
  → p.base + {entry} + 1532 < 2 ^ 47
  → measureRoom (measureInput site) prior
  → inputPointer (measureInput site) prior ≡ src.start
  → (input : (src.end ≤ prior.register StoreSp - 16) ⊎ (prior.register StoreSp ≤ src.start))
  → (apart : (src.end ≤ prior.register StoreSp + 96) ⊎ (prior.register StoreSp + 104 ≤ src.start))
  → (p.base + {entry + 1533} ≤ prior.register StoreSp - 16) ⊎ (prior.register StoreSp + 112 ≤ p.base + {entry + 967})
  → argMeasure (argDecode src.units) < 2 ^ 64
  → let caller = measureCaller site prior (p.base + {entry}) in
    let original = measureOriginal site prior (p.base + {entry}) above src apart in
    let top = (measurePrepare site prior (p.base + {entry}) above).0 in
    let s = measureFrom site caller (p.base + {entry}) in
    let span = measureSpan site caller (p.base + {entry}) original (omega only (top, frame)) (omega only (top, frame, input)) in
    let back = p.base + {entry} + measureBack site in
    let inner = measureEnter s (p.base + {entry}) in
    let done = measureDone s (p.base + {entry}) (argDecode span.units) in
    let after = encoderPop done (p.base + {entry} + 1529) in
    let returned = encoderPop (measureAdd after) (p.base + {ret}) in
    measureResult s (p.base + {entry}) span
{checks}
      × measureInvoked caller back (measureDisp site) (p.base + {entry} + 1331)
      × measureExit s (p.base + {entry}) span back
      × ((measureAdd after).bytes (p.base + {ret}) ≡ 0xc3)
      × (caller.register StoreCx ≡ src.start)
      × (caller.bytes ≡ measureSave site (prior.register StoreSp) (prior.register StoreCx) prior.bytes)
      × ((encoderPop (measureAdd after) (p.base + {ret})).register StoreSp ≡ prior.register StoreSp)
      × ((encoderPop (measureAdd after) (p.base + {ret})).bytes
          ≡ measureOne site (p.base + {entry}) (prior.register StoreSp) (prior.register StoreCx) (argDecode src.units) prior.bytes)
      × (returned.register StoreSi ≡ prior.register StoreSi)
      × (site ≡ measureEnv → 0 < prior.register StoreSi → prior.register StoreSi < 2 ^ 64
          → (src.end ≤ prior.register StoreSp + 96) ⊎ (prior.register StoreSp + 112 ≤ src.start)
          → measureCycle prior returned (p.base + {entry}) src)
argMeasureRun{index} room source p d a enough calls site prior stable {" ".join(params)} retByte src frame above user address ptr input apart code fits =
  let loaded = argFetch{index} room source p d a enough calls in
  let entry = p.base + {entry} in
  let caller = measureCaller site prior entry in
  let prepared = measurePrepare site prior entry above in
  let top = prepared.0 in
  let kept = measurePriorByte site prior entry above in
  let original = measureOriginal site prior entry above src apart in
  let cursor = measurePointer (measureInput site) prior entry address ∙ ptr in
  let back = entry + measureBack site in
  let target = measureTarget site in
  let invoke = measureInvokeRun caller back (measureDisp site) (entry + 1331)
    omega (omega only target.0) omega target.1 in
  let s = measureFrom site caller entry in
  let span = measureSpan site caller entry original omega omega in
  let sp : s.register StoreSp + 8 ≡ caller.register StoreSp = invoke.2 in
  let push = stored_writes 8 (caller.register StoreSp - 8) back caller.bytes in
  let same : (i : ℕ) → 1331 ≤ i → i < 1533 → s.bytes (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)) =
    λ i lo hi. push.keeps (p.base + ({entry} + i)) omega ∙ kept (p.base + ({entry} + i)) omega ∙ stable i (inr (lo, hi)) in
  let trace = measureRead s entry span omega user (invoke.3 ∙ cursor) omega fits in
  let word : readWord 8 (s.register StoreSp) s.bytes ≡ back =
    read_back (caller.register StoreSp - 8) back caller.bytes (omega only (target.2, user)) in
  let leave = measureLeave s entry span back trace omega word (omega only (target.2, user)) in
  let memory = measureMemory site caller entry span omega trace fits prior.bytes (prior.register StoreCx)
    (rw top prepared.1) in
  let returned = encoderPop (measureAdd (measureResume s entry (argDecode src.units))) (entry + 1344) in
  let result : returned.bytes ≡ measureOne site entry (prior.register StoreSp) (prior.register StoreCx)
      (argDecode src.units) prior.bytes =
    memory ∙ ap (λ (base : ℕ). measureOne site entry base (prior.register StoreCx) (argDecode src.units) prior.bytes) top in
  let outside : (q : ℕ) → (q < prior.register StoreSp - 16) ⊎ (prior.register StoreSp + 112 ≤ q)
      → returned.bytes q ≡ prior.bytes q =
    λ q out. ap (λ (m : ℕ → ℕ). m q) result
      ∙ measureUntouched site entry (prior.register StoreSp) (prior.register StoreCx)
          (argDecode src.units) prior.bytes frame above q omega omega ∙ measureSaveKeeps site (prior.register StoreSp) (prior.register StoreCx) prior.bytes q omega in
  let count : returned.register StoreSi ≡ prior.register StoreSi = measureSi site prior entry in
  (trace,
{evidence},
    invoke, leave, leave.4 (p.base + {ret}) omega ∙ trace.9 (p.base + {ret}) omega
      ∙ same 1344 omega omega ∙ loaded 1344 (inr (inr (omega, omega))) ∙ retByte,
    cursor, prepared.1, leave.1 ∙ sp ∙ top, result, count,
    λ env pos small out. measureCycleRun prior returned entry src frame above (leave.1 ∙ sp ∙ top) count
      (result ∙ ap (λ (kind : MeasureSite). measureOne kind entry (prior.register StoreSp)
        (prior.register StoreCx) (argDecode src.units) prior.bytes) env)
      (sym (ap (λ (kind : MeasureSite). inputPointer (measureInput kind) prior) env) ∙ ptr) pos small input out)
"""
    )


def env_count_claim(data, index, entry):
    expected = bytes.fromhex(
        "4889442448 31c9 4885c0 0f846d030000 66833800 7410 48ffc1 "
        "4883c002 668378fe00 75f5 ebea 48894c2450 e951020000"
    )
    pc = entry + 305
    raw = data[pc : pc + len(expected)]
    if len(raw) != 48:
        raise ValueError("truncated environment counting loop")
    source = "".join(f"  → source.byte {pc + i} ≡ {v}\n" for i, v in enumerate(raw))
    params = " ".join(f"b{i}" for i in range(48))
    reads = ", ".join(
        f"{'s' if i < 5 else 'saved'}.bytes (p.base + {pc + i})" for i in range(43)
    )
    jump = ", ".join(f"done.bytes (p.base + {pc + i})" for i in range(43, 48))
    proofs = []
    for i in range(48):
        q = f"(p.base + {pc + i})"
        keep = f"frame.2 {q} omega ∙ " if i >= 43 else ""
        if i >= 5:
            keep += f"kept {q} omega ∙ "
        proofs.append(
            keep
            + f"stable {305 + i} omega omega ∙ loaded {305 + i} (inl (omega, omega)) ∙ b{i}"
        )
    prefix = ",\n      ".join(proofs[:43])
    suffix = ",\n      ".join(proofs[43:])
    initial = ", ".join(map(str, expected[:43]))
    final = ", ".join(map(str, expected[43:]))
    return f"""
argCount{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw[:43]))} ] [ {initial} ]
argCount{index}Code = refl

argCount{index}Jump : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw[43:]))} ] [ {final} ]
argCount{index}Jump = refl

argCount{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → ((i : ℕ) → 305 ≤ i → i < 353 → s.bytes (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)))
{source}  → let sp = s.register StoreSp in
    let saved = envSave s (p.base + {entry}) in
    sp + 88 ≤ 2 ^ 64 → s.register StoreAx < 2 ^ 64
    → (sp + 88 ≤ p.base + {pc + 5}) ⊎ (p.base + {pc + 48} ≤ sp + 72)
    → (◌≡◌ {{A = List ℕ}} [ {reads} ] [ {initial} ])
      × (saved.register StoreCx ≡ 0)
      × (s.register StoreAx ≡ 0 → envApiBranch (saved.register StoreAx) ≡ 1198)
      × (0 < s.register StoreAx → (spans : List (ArgSpan saved.bytes))
        → envBlock saved.bytes spans (s.register StoreAx)
        → let n = argEntries (argDecodeAll saved.bytes spans) in
          let done = envFinish saved (p.base + {entry}) n in
          n < 2 ^ 64
          → (envApiBranch (saved.register StoreAx) ≡ 321)
            × envCountTrace saved.bytes spans (saved.register StoreAx) (saved.register StoreCx) n
            × (readWord 8 (sp + 72) done.bytes ≡ s.register StoreAx)
            × (readWord 8 (sp + 80) done.bytes ≡ n)
            × (◌≡◌ {{A = List ℕ}} [ {jump} ] [ {final} ])
            × (353 + 593 ≡ 946)
            × envHandoff s (p.base + {entry}) n
            × ((cursors : ℕ → ℕ) (args : ArgStrings)
              → 16 ≤ sp → sp + 112 ≤ 2 ^ 64 → p.base + {entry} + 1532 < 2 ^ 47
              → argBudget args (argDecodeAll saved.bytes spans) < 2 ^ 64
              → measuredHandoff s (p.base + {entry}) cursors args (argDecodeAll saved.bytes spans))
            × ((args : ArgStrings) → measureApart saved.bytes spans sp
              → 16 ≤ sp → sp + 112 ≤ 2 ^ 64 → p.base + {entry} + 1532 < 2 ^ 47
              → argBudget args (argDecodeAll saved.bytes spans) < 2 ^ 64
              → measureBlockResult s (p.base + {entry}) args spans)
            × ((argv : List (ArgSpan saved.bytes))
              → argvInputs saved.bytes argv (s.register Store14) 0 sp
              → readWord 4 (sp + 64) saved.bytes ≡ argEntries (argDecodeAll saved.bytes argv)
              → argEntries (argDecodeAll saved.bytes argv) < 2 ^ 31
              → measureApart saved.bytes spans sp
              → 16 ≤ sp → sp + 112 ≤ 2 ^ 64 → p.base + {entry} + 1532 < 2 ^ 47
              → argBudget (argDecodeAll saved.bytes argv) (argDecodeAll saved.bytes spans) < 2 ^ 64
              → argvResult s (p.base + {entry}) argv spans))
argCount{index} room source p d a enough calls s stable {params} space fits apart =
  let loaded = argFetch{index} room source p d a enough calls in
  let sp = s.register StoreSp in
  let saved = envSave s (p.base + {entry}) in
  let effect = envSaveEffect s (p.base + {entry}) space in
  let kept : (q : ℕ) → (q < sp + 72) ⊎ (sp + 80 ≤ q) → saved.bytes q ≡ s.bytes q =
    λ q out. rw effect.2 ((stored_writes 8 (sp + 72) (s.register StoreAx) s.bytes).keeps q omega) in
  (rw ({prefix}) argCount{index}Code, effect.0, λ null. rw (effect.1, null) envApiNull,
    λ valid spans block small.
      let n = argEntries (argDecodeAll saved.bytes spans) in
      let frame = envFrame s (p.base + {entry}) n space fits small in
      (rw effect.1 (envApiOK _ valid),
        (envCountRun saved.bytes spans (s.register StoreAx) (saved.register StoreCx) n
          block (omega only effect.0) small),
        frame.0, frame.1, rw ({suffix}) argCount{index}Jump, refl,
        envTransfer s (p.base + {entry}) n space fits small,
        λ cursors args low high user bound.
          measureTransfer s (p.base + {entry}) cursors args (argDecodeAll saved.bytes spans)
            low high user bound (envTransfer s (p.base + {entry}) n space fits small),
        λ args separate low high user bound.
          measureBlockRun s (p.base + {entry}) args spans block separate low high user fits small bound,
        λ argv inputs count limit separate low high user bound.
          argvRun s (p.base + {entry}) argv spans inputs count limit block separate low high user fits small bound))
"""


def reader_claim(data, index, entry):
    """Bind the selected caller, convert and UTF-16 reader to the linked image."""
    if len(data) < entry + 577:
        raise ValueError("truncated encoder caller")
    sites = (
        (411, "498b0cf6e896000000"),
        (451, "48894c2460e86d000000"),
        (507, "498b0e488d7c2470e832000000"),
        (570, "4c892f4883c708"),
    )
    offsets = [
        start + i for start, code in sites for i in range(len(bytes.fromhex(code)))
    ]
    input_expected = ", ".join(
        map(str, bytes.fromhex("".join(code for _, code in sites)))
    )
    input_raw = ", ".join(str(data[entry + i]) for i in offsets)
    input_source = "".join(
        f"  → source.byte {entry + i} ≡ {data[entry + i]}\n" for i in offsets
    )
    input_params = " ".join(f"c{i}" for i in offsets)

    # A save, a CALL and a table store can each change later fetches.
    def fetch(i):
        if i < 570:
            if 456 <= i < 461 or 415 <= i < 420 or 515 <= i < 520:
                return (
                    f"(inputReady path caller (p.base + {entry}))",
                    f"atCall {i} omega omega",
                )
            return "caller", f"atCaller {i} omega omega"
        if i < 573:
            return (
                f"(inputCall path caller (p.base + {entry}))",
                f"atConvert {i - 570} omega",
            )
        return "prior", f"atAdvance {i - 573} omega"

    input_reads = ", ".join(
        f"{fetch(i)[0]}.bytes (p.base + {entry + i})" for i in offsets
    )
    input_proofs = ",\n      ".join(
        f"{fetch(i)[1]} ∙ loaded {i} (inl (omega, omega)) ∙ c{i}" for i in offsets
    )
    begin = entry + 425
    begin_raw = data[begin : begin + 21]
    begin_source = "".join(
        f"  → source.byte {begin + i} ≡ {v}\n" for i, v in enumerate(begin_raw)
    )
    begin_params = " ".join(f"z{i}" for i in range(21))
    begin_reads = ", ".join(
        f"{'s' if i < 7 else 'caller'}.bytes (p.base + {begin + i})" for i in range(21)
    )
    begin_proofs = ",\n      ".join(
        ("" if i < 7 else f"reads.4 (p.base + {begin + i}) omega ∙ ")
        + f"stable {425 + i} omega omega ∙ loaded {425 + i} (inl (omega, omega)) ∙ z{i}"
        for i in range(21)
    )
    gate = entry + 446
    gate_raw = data[gate : gate + 5]
    gate_source = "".join(
        f"  → source.byte {gate + i} ≡ {v}\n" for i, v in enumerate(gate_raw)
    )
    gate_params = " ".join(f"g{i}" for i in range(5))
    gate_reads = ", ".join(f"caller.bytes (p.base + {gate + i})" for i in range(5))
    gate_after = ", ".join(f"returned.bytes (p.base + {gate + i})" for i in range(5))
    gate_proofs = ",\n      ".join(
        f"atCaller {446 + i} omega omega ∙ loaded {446 + i} (inl (omega, omega)) ∙ g{i}"
        for i in range(5)
    )
    gate_again = ",\n      ".join(
        f"resumed.4 (p.base + {gate + i}) omega omega ∙ after {446 + i} omega omega"
        f" ∙ loaded {446 + i} (inl (omega, omega)) ∙ g{i}"
        for i in range(5)
    )
    resume = entry + 461
    env_bytes = data[resume : resume + 21]
    env_source = "".join(
        f"  → source.byte {resume + i} ≡ {v}\n" for i, v in enumerate(env_bytes)
    )
    env_params = " ".join(f"e{i}" for i in range(21))
    env_reads = ", ".join(f"returned.bytes (p.base + {resume + i})" for i in range(21))
    env_proofs = ",\n      ".join(
        f"resumed.4 (p.base + {resume + i}) omega omega ∙ after {461 + i} omega omega"
        f" ∙ loaded {461 + i} (inl (omega, omega)) ∙ e{i}"
        for i in range(21)
    )
    setup = entry + 577
    instructions = data[setup : setup + 13]
    if len(instructions) != 13:
        raise ValueError("truncated encoder register setup")
    setup_source = "".join(
        f"  → source.byte {setup + i} ≡ {v}\n" for i, v in enumerate(instructions)
    )
    setup_params = " ".join(f"a{i}" for i in range(13))
    setup_reads = ", ".join(f"prior.bytes (p.base + {setup + i})" for i in range(13))
    setup_proofs = ",\n      ".join(
        f"atSetup {i} omega ∙ loaded {577 + i} (inl (omega, omega)) ∙ a{i}"
        for i in range(13)
    )
    expected = "[ 0x4d, 0x89, 0xe8, 0x4c, 0x8b, 0x4c, 0x24, 96, 0xe8, 243, 2, 0, 0 ]"
    pc = entry + 1347
    raw = data[pc : pc + 67]
    if len(raw) != 67:
        raise ValueError("truncated UTF-16 encoder reader")
    source = "".join(f"  → source.byte {pc + i} ≡ {b}\n" for i, b in enumerate(raw))
    params = " ".join(f"b{i}" for i in range(67))
    reads = ", ".join(f"later (p.base + {pc + i})" for i in range(67))
    proofs = ",\n      ".join(
        f"kept (p.base + {pc + i}) omega omega ∙ before {i} omega"
        f" ∙ loaded {1347 + i} (inr (inr (omega, omega))) ∙ b{i}"
        for i in range(67)
    )
    return (
        env_count_claim(data, index, entry)
        + f"""
argGate{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, gate_raw))} ] envGateCode
argGate{index}Code = refl

argGate{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (caller : StoreCore)
  → ((i : ℕ) → 446 ≤ i → i < 451 → caller.bytes (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)))
{gate_source}  → (◌≡◌ {{A = List ℕ}} [ {gate_reads} ] envGateCode)
      × (caller.register StoreSi ≡ 0 → envGate (caller.register StoreSi) ≡ 482)
      × (0 < caller.register StoreSi → envGate (caller.register StoreSi) ≡ 451)
argGate{index} room source p d a enough calls caller atCaller {gate_params} =
  let loaded = argFetch{index} room source p d a enough calls in
  (rw ({gate_proofs}) argGate{index}Code, λ empty. rw empty envGateDone, envGateMore _)

argBegin{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, begin_raw))} ]
    [ 0x48, 0xc7, 7, 0, 0, 0, 0, 0x48, 0x83, 0xc7, 8,
      0x48, 0x8b, 0x4c, 0x24, 72, 0x48, 0x8b, 0x74, 0x24, 80 ]
argBegin{index}Code = refl

argBegin{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (s : StoreCore)
  → ((i : ℕ) → 425 ≤ i → i < 451 → s.bytes (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)))
{begin_source}{gate_source}  → let sp = s.register StoreSp in
    let di = s.register StoreDi in
    let caller = envBegin s (p.base + {entry}) in
    let n = readWord 8 (sp + 80) s.bytes in
    sp + 88 ≤ 2 ^ 64 → di + 8 < 2 ^ 64
    → (di + 8 ≤ sp + 72) ⊎ (sp + 88 ≤ di)
    → (di + 8 ≤ p.base + {begin + 7}) ⊎ (p.base + {gate + 5} ≤ di)
    → (◌≡◌ {{A = List ℕ}} [ {begin_reads} ]
       [ 0x48, 0xc7, 7, 0, 0, 0, 0, 0x48, 0x83, 0xc7, 8,
         0x48, 0x8b, 0x4c, 0x24, 72, 0x48, 0x8b, 0x74, 0x24, 80 ])
      × (caller.register StoreCx ≡ readWord 8 (sp + 72) s.bytes)
      × (caller.register StoreSi ≡ n)
      × (caller.register StoreDi ≡ di + 8)
      × (caller.register StoreSp ≡ sp)
      × (◌≡◌ {{A = List ℕ}} [ {gate_reads} ] envGateCode)
      × (n ≡ 0 → envGate (caller.register StoreSi) ≡ 482)
      × (0 < n → envGate (caller.register StoreSi) ≡ 451)
argBegin{index} room source p d a enough calls s stable {begin_params} {gate_params} frame fits slots code =
  let sp = s.register StoreSp in
  let caller = envBegin s (p.base + {entry}) in
  let loaded = argFetch{index} room source p d a enough calls in
  let reads = envBeginReads s (p.base + {entry}) frame fits in
  let gate = argGate{index} room source p d a enough calls caller
    (λ i low high. reads.4 (p.base + ({entry} + i)) omega ∙ stable i omega high) {gate_params} in
  let ptr = reads.0 ∙ load_cong 8 (sp + 72) (sp + 72) s.bytes caller.bytes
    (λ i ok. ap (◌% 256) (reads.4 (sp + 72 + i) omega)) in
  let n = reads.1 ∙ load_cong 8 (sp + 80) (sp + 80) s.bytes caller.bytes
    (λ i ok. ap (◌% 256) (reads.4 (sp + 80 + i) omega)) in
  (rw ({begin_proofs}) argBegin{index}Code, ptr, n, reads.2, reads.3, gate.0,
     λ empty. gate.1 (n ∙ empty), λ more. gate.2 (omega only (n, more)))

argEnv{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, env_bytes))} ] envCode
argEnv{index}Code = refl

argInput{index}Code : ◌≡◌ {{A = List ℕ}} [ {input_raw} ] [ {input_expected} ]
argInput{index}Code = refl

argSetup{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, instructions))} ] {expected}
argSetup{index}Code = refl

argReader{index}Code : ◌≡◌ {{A = List ℕ}} [ {", ".join(map(str, raw))} ] readerCode
argReader{index}Code = refl

argReader{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p) → (prior caller : StoreCore) (path : InputPath)
  → inputRoom path caller → 8 ≤ caller.register StoreSp
  → prior ≡ inputPrior path caller (p.base + {entry})
  → ((i : ℕ) → 411 ≤ i → i < 1414 → caller.bytes (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)))
  → (p.base + {entry + 1414} ≤ caller.register StoreSp + 96) ⊎ (caller.register StoreSp + 104 ≤ p.base + {entry + 411})
  → 8 ≤ (inputReady path caller (p.base + {entry})).register StoreSp
  → (p.base + {entry + 1414} ≤ (inputReady path caller (p.base + {entry})).register StoreSp - 8)
      ⊎ ((inputReady path caller (p.base + {entry})).register StoreSp ≤ p.base + {entry + 411})
  → (inputCall path caller (p.base + {entry})).register StoreDi + 8 ≤ 2 ^ 64
  → (p.base + {entry + 1414} ≤ (inputCall path caller (p.base + {entry})).register StoreDi)
      ⊎ ((inputCall path caller (p.base + {entry})).register StoreDi + 8 ≤ p.base + {entry + 411})
{input_source}{gate_source}{env_source}{setup_source}{source}  → (span : ArgSpan prior.bytes) (limit : ℕ)
  → inputPointer path caller ≡ span.start
  → readWord 8 (caller.register StoreSp + 88) caller.bytes ≡ limit
  → ((inputCall path caller (p.base + {entry})).register StoreDi + 8 ≤ caller.register StoreSp + 88)
      ⊎ (caller.register StoreSp + 96 ≤ (inputCall path caller (p.base + {entry})).register StoreDi)
  → 16 ≤ prior.register StoreSp → prior.register StoreSp + 104 ≤ 2 ^ 64
  → p.base + {entry} + 1532 < 2 ^ 47
  → 0 < prior.register Store13 → prior.register Store13 ≤ limit → limit + 4 < 2 ^ 64
  → (prior.register StoreSp + 8 ≤ prior.register Store13) ⊎ (limit ≤ prior.register StoreSp - 16)
  → (span.end ≤ prior.register Store13) ⊎ (limit ≤ span.start)
  → (span.end ≤ prior.register StoreSp - 16) ⊎ (prior.register StoreSp ≤ span.start)
  → (p.base + {pc + 67} ≤ prior.register Store13) ⊎ (limit ≤ p.base + {pc})
  → (p.base + {pc + 67} ≤ prior.register StoreSp - 16) ⊎ (prior.register StoreSp ≤ p.base + {pc})
  → let prepared = encoderSetup prior (p.base + {entry}) in
    let s = encoderEnter prepared (p.base + {entry}) in
    let cs = argDecode span.units in
    (◌≡◌ {{A = List ℕ}} [ {setup_reads} ] {expected})
      × (◌≡◌ {{A = List ℕ}} [ {input_reads} ] [ {input_expected} ])
      × inputResult path caller (p.base + {entry})
      × encoderCalls prepared (p.base + {entry})
      × (s.register StoreCx ≡ span.start)
      × (s.register Store8 ≡ prior.register Store13)
      × (s.register Store9 ≡ limit)
      × liveReader (λ later. [ {reads} ]) cs s.bytes (s.register StoreCx) span.end
          (s.register StoreSp) (s.register Store8) (s.register Store9) 0
      × encodeToConvert cs s limit (p.base + {entry})
      × (◌≡◌ {{A = List ℕ}} [ {gate_reads} ] envGateCode)
      × (caller.register StoreSi ≡ 0 → envGate (caller.register StoreSi) ≡ 482)
      × (path ≡ inputEnv
          → 0 < caller.register StoreSi → caller.register StoreSi < 2 ^ 64
          → caller.register StoreSp + 104 ≤ 2 ^ 64
          → caller.register StoreDi + 8 ≤ 2 ^ 64
          → (caller.register StoreDi + 8 ≤ caller.register StoreSp - 8) ⊎ (caller.register StoreSp ≤ caller.register StoreDi)
          → (caller.register StoreDi + 8 ≤ caller.register StoreSp + 96) ⊎ (caller.register StoreSp + 104 ≤ caller.register StoreDi)
          → (prior.register StoreSp + 112 ≤ prior.register Store13) ⊎ (limit ≤ prior.register StoreSp + 104)
          → (p.base + {resume + 21} ≤ prior.register Store13) ⊎ (limit ≤ p.base + {gate})
          → (p.base + {resume + 21} ≤ prior.register StoreSp - 16) ⊎ (prior.register StoreSp ≤ p.base + {gate})
          → prior.register Store13 + argMeasure cs ≤ limit
          → let returned = envReturned cs prior limit (p.base + {entry}) in
            let restored = envReload returned (p.base + {entry}) in
            convertOK (envPopped cs prior limit (p.base + {entry})) (p.base + {entry} + 590)
                (p.base + {entry} + 461) (argMeasure cs)
              × (returned.register StoreSp ≡ caller.register StoreSp)
              × (◌≡◌ {{A = List ℕ}} [ {env_reads} ] envCode)
              × (restored.register StoreCx ≡ span.start)
              × envTrace span.units restored.bytes (restored.register StoreCx) span.end
              × (◌≡◌ {{A = List ℕ}} [ {gate_after} ] envGateCode)
              × envCycle caller restored span.end)
argReader{index} room source p d a enough calls prior caller path readable frame origin atCaller env readyFrame returnSlot tableFits ptrSlot {input_params} {gate_params} {env_params} {setup_params} {params} span limit rcx cap capApart
    space stack user pos lo high apart input slot code scratch =
  let loaded = argFetch{index} room source p d a enough calls in
  let gate = argGate{index} room source p d a enough calls caller
    (λ i low high. atCaller i omega omega) {gate_params} in
  let saved = λ (i : ℕ) (low : 411 ≤ i) (high : i < 1414).
    inputKeeps path caller (p.base + {entry}) (p.base + ({entry} + i)) readable
      omega omega readyFrame tableFits omega in
  let atCall = λ (i : ℕ) (low : 411 ≤ i) (high : i < 1414).
    (saved i low high).0 ∙ atCaller i low high in
  let atConvert = λ (i : ℕ) (valid : i < 3).
    (saved (570 + i) omega omega).1 ∙ atCaller (570 + i) omega omega in
  let after : (i : ℕ) → 411 ≤ i → i < 1414 → prior.bytes (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)) =
    λ i low high. rw origin ((saved i low high).2 ∙ atCaller i low high) in
  let atAdvance = λ (i : ℕ) (valid : i < 4). after (573 + i) omega omega in
  let atSetup = λ (i : ℕ) (valid : i < 13). after (577 + i) omega omega in
  let stable = λ (i : ℕ) (valid : i < 67). after (1347 + i) omega omega in
  let prepared = encoderSetup prior (p.base + {entry}) in
  let s = encoderEnter prepared (p.base + {entry}) in
  let regs = encoderInputs prior (p.base + {entry}) stack in
  let pathRun = inputRun path caller (p.base + {entry}) readable frame omega in
  let rcxValue : prior.register StoreCx ≡ span.start = rw origin (pathRun.2 ∙ rcx) in
  let start = regs.0 ∙ rcxValue in
  let readySp = inputSp path caller (p.base + {entry}) in
  let priorSp : prior.register StoreSp + 8 ≡ caller.register StoreSp = rw origin pathRun.3 in
  let addr : prior.register StoreSp + 96 ≡ caller.register StoreSp + 88 = omega in
  let limitKept : (i : ℕ) → i < 8 → prior.bytes (caller.register StoreSp + 88 + i)
      ≡ caller.bytes (caller.register StoreSp + 88 + i) =
    λ i valid. rw origin (inputKeeps path caller (p.base + {entry}) (caller.register StoreSp + 88 + i)
      readable omega omega readyFrame tableFits omega).2 in
  let word = load_cong 8 (caller.register StoreSp + 88) (caller.register StoreSp + 88)
    caller.bytes prior.bytes (λ i valid. ap (◌% 256) (limitKept i valid)) in
  let capValue : readWord 8 (prior.register StoreSp + 96) prior.bytes ≡ limit = rw addr (word ∙ cap) in
  let bound = regs.2 ∙ capValue in
  let push = encodePush prepared (p.base + {entry}) omega user in
  let sp : s.register StoreSp ≡ prior.register StoreSp - 8 = refl in
  let dst : s.register Store13 ≡ prior.register Store13 = refl in
  let before : (i : ℕ) → i < 67 → s.bytes (p.base + ({entry} + (1347 + i)))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + (1347 + i))) =
    λ i valid. push.3 (p.base + ({entry} + (1347 + i))) omega ∙ stable i valid in
  let cs = argDecode span.units in
  let trace = readerRun cs prior.bytes span.start span.end span.fits span.byteBound
    (argDecodeReads span.units prior.bytes span.start span.end span.source) in
  (rw ({setup_proofs}) argSetup{index}Code,
    rw ({input_proofs}) argInput{index}Code, pathRun, push.0, start, regs.1, bound,
    rw (start, regs.1, bound) (liveRun (λ later. [ {reads} ]) cs prior.bytes s.bytes span.start span.end
      (s.register StoreSp) (s.register Store13) limit 0
      omega lo high omega input omega (λ q l h. push.3 q omega)
      (λ later kept. rw ({proofs}) argReader{index}Code) trace),
    encodeToCaller cs s limit (p.base + {entry}) omega lo high omega user omega push.1,
    gate.0, gate.1,
    λ selected count bounded frameRoom diRoom outer cursor savedApart text gap fits.
      let original : caller.register StoreCx ≡ span.start =
        let value : inputPointer path caller ≡ caller.register StoreCx = rw selected refl in
        omega only (value, rcx) in
      let slots = envSlots caller (p.base + {entry}) frame frameRoom
        (omega only (original, span.fits, argReadable span.units prior.bytes span.start span.end span.source))
        omega diRoom outer cursor in
      let ret : readWord 8 (prior.register StoreSp) prior.bytes ≡ p.base + {entry} + 461 =
        rw (origin, selected) slots.0 in
      let addr : prior.register StoreSp + 104 ≡ caller.register StoreSp + 96 = omega in
      let savedWord : readWord 8 (prior.register StoreSp + 104) prior.bytes ≡ span.start =
        rw (addr, origin, selected) (slots.1 ∙ original) in
      let resumed = envResume prior (p.base + {entry}) limit span space omega user lo fits high
        apart savedApart input slot ret savedWord in
      let returned = envReturned cs prior limit (p.base + {entry}) in
      let restored = envReload returned (p.base + {entry}) in
      let preserved : restored.register StoreSi ≡ caller.register StoreSi =
        let initial : prior.register StoreSi ≡ caller.register StoreSi = rw (origin, selected) refl in
        initial in
      (resumed.0, resumed.1 ∙ priorSp, rw ({env_proofs}) argEnv{index}Code, resumed.2, resumed.3,
        rw ({gate_again}) argGate{index}Code, envCycleRun caller restored span.end preserved count bounded))
"""
    )


def failure_claim(data, index, entry):
    """Check stderr dispatch and the common exit after either growth failure."""
    iat = unpack_from("<I", data, 296)[0]
    exit_args = (
        f"sp (p.base + {iat}) (p.base + {entry + 944}) (growImmediate failExit 1)"
    )
    write = f"written sp (p.base + {entry + 1260}) (p.base + {iat}) h (p.base + {entry + 1265}) failText"
    message = ", ".join(f"m (b + {entry + i})" for i in range(1265, 1331))
    blocks = (
        (1198, 9, "failRequest", "mem", ""),
        (1207, 19, "failTests", "returned", "after"),
        (1226, 30, "failSetup", "returned", "after"),
        (1256, 4, "failCall", "written", "after"),
        (1265, 66, "failText", "written", "after"),
        (1260, 5, "failJump", "done", "finish"),
        (936, 10, "failExit", "done", "finish"),
        (936, 10, "failExit", "returned", "after"),
    )
    closed, source, params, checks, terms = linked_blocks(
        data, index, entry, blocks, "argFailure", "effect.9"
    )
    return (
        "".join(closed)
        + f"""
argMessage{index} : (m : ℕ → ℕ) (b : ℕ)
  → ◌≡◌ {{A = List ℕ}} [ {message} ] failText
  → bytesAt m (b + {entry + 1265}) 66 ≡ failText
unfolding bytesAt
argMessage{index} m b contents = relativeBytes m b {entry + 1265} 66 ∙ contents

argFailure{index} : (room : ℕ) (source : LoadFile) (p : LoadedProcess)
  → Documented source loadedImage{index} p → Assumed room loadedImage{index} p
  → 215 ≤ room → (calls : StartCalls sample{index} p)
{"".join(source)}  → (mem : ℕ → ℕ) (sp reply new : ℕ)
  → (reply % 2 ^ 32 ≡ 0) ⊎ ((0 < reply % 2 ^ 32) × (new ≡ 0)) → sp + 68 ≤ 2 ^ 64
  → ((i : ℕ) → 936 ≤ i → i < 1331 → mem (p.base + ({entry} + i))
      ≡ beforeArgs sample{index} p calls (p.base + ({entry} + i)))
  → (growNext reply new ≡ 1198) × {checks[0]}
    × ((returned : ℕ → ℕ) (h : ℕ) → h < 2 ^ 64
      → ((i : ℕ) → 936 ≤ i → i < 1331 → returned (p.base + ({entry} + i)) ≡ mem (p.base + ({entry} + i)))
      → let written = failStore returned sp in
        {checks[1]}
          × failEffect returned sp h
          × (failTarget h ≡ 936 → {checks[7]} × FailureExit returned {exit_args})
          × (failTarget h ≡ 1226
            → (p.base + {entry + 1331} ≤ sp + 32) ⊎ (sp + 40 ≤ p.base + {entry + 1256})
            → {checks[2]} × {checks[3]} × {checks[4]}
              × (8 ≤ sp → sp % 16 ≡ 0 → p.base + {entry + 1260} < 2 ^ 64
                → (p.base + {iat + 96} ≤ sp - 8) ⊎ (sp ≤ p.base + {iat + 88})
                → (p.base + {entry + 1331} ≤ sp - 8) ⊎ (sp ≤ p.base + {entry + 1265})
                → WriteBound {write})
              × ((done : ℕ → ℕ)
                → ((i : ℕ) → 936 ≤ i → i < 1265 → done (p.base + ({entry} + i)) ≡ mem (p.base + ({entry} + i)))
                → {checks[5]} × {checks[6]} × FailureExit done {exit_args})))
argFailure{index} room source p d a enough calls {" ".join(params)} mem sp reply new failed high stable =
  let loaded = argFetch{index} room source p d a enough calls in
  (growFailed reply new failed, {terms[0]}, λ returned h handle after.
    let effect = failRun returned sp h high in
    ({terms[1]}, effect, λ skip. ({terms[7]}, failureExit returned {exit_args} effect.12),
      λ write apart.
        let textBytes : ◌≡◌ {{A = List ℕ}} [ {message.replace("m (b", "(failStore returned sp) (p.base")} ] failText = {terms[4]} in
        ({terms[2]}, {terms[3]}, textBytes,
          λ room aligned fits slot clear. writeBind {write.replace("written", "(failStore returned sp)")}
            room aligned fits handle (λ q lo hi. omega only (lo, hi, slot, room))
            (λ q lo hi. omega only (lo, hi, clear, room)) effect.8 refl
            (argMessage{index} (failStore returned sp) p.base textBytes),
          λ done finish. ({terms[5]}, {terms[6]}, failureExit done {exit_args} effect.12))))
"""
    )
