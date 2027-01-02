# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Bind the argument sizing and encoding paths to the linked prestart block."""

from struct import unpack_from

# Hex strings denote fixed instructions. Other entries generate four
# little-endian bytes from the arithmetic used in the AnTT proof.
BLOCKS = (
    (353, ("488b4c245048634424404801c84883c00548c1e0034c89ed4829c54883e5f04889ef",)),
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
            "31c00fb7114883c1024189d24181e200fc00004181fa00d800007529",
            "440fb7114181ea00dc00004181faff030000771581ea00d80000c1e20a428d9412",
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
            "415a4c8d1d17000000430a5413ff4188104d01d085d20f854affffffc331c0c300c0e0f0",
        ),
    ),
)


def expected(parts):
    words = []
    for part in parts:
        if part.startswith(("arg", "string_", "(")):
            words.extend(f"little {part} {i}" for i in range(4))
        else:
            words.extend(map(str, bytes.fromhex(part)))
    return words


def argument_claims(data, index, slots):
    entry = unpack_from("<I", data, 104)[0]
    iat = unpack_from("<I", data, 296)[0]
    for offset, function in ((8, "VirtualAlloc"), (16, "VirtualFree")):
        if slots.get(iat + offset) != ("kernel32.dll", function):
            raise ValueError("unexpected argument allocation import")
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
  → (i : ℕ) → ((353 ≤ i) × (i < 387)) ⊎ (((1042 ≤ i) × (i < 1198)) ⊎ ((1331 ≤ i) × (i < 1537)))
  → beforeArgs sample{index} p calls (p.base + ({entry} + i)) ≡ source.byte ({entry} + i)
argFetch{index} room source p d a enough calls i site =
  let kept = startKeeps room loadedImage{index} p sample{index} calls a enough refl in
  let loaded = loadEntry{index} room source p d a in
  kept ({entry} + i) omega (inl omega)
    ∙ (loaded.2 ({entry} + i) omega omega).0
    ∙ resolved_text sample{index} source.byte 0 (replacementAt p sample{index}.imports)
        ({entry} + i) omega omega
"""
    )
