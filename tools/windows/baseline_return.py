# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Check the two Baseline frames of the linked return fixture."""

from struct import unpack_from


def frames(data, text, entry, call, dispatch, index):
    get = text + 16
    main = text + 96
    trap = text + 1744
    if not main + 53 <= entry < trap < trap + 3 <= dispatch - 7:
        raise ValueError("unexpected Baseline layout")
    if data[trap : trap + 3] != bytes.fromhex("cc0f0b"):
        raise ValueError("unexpected stack trap")
    # Save RBP at rsp-8, set RBP, compare rbp-80 with R15 (signed jl).
    prefix = bytes.fromhex("48896c24f8488d6c24f8488d45b0493bc70f8c")
    # Spill and restore at rbp-24, restore RSP and RBP, return.
    suffix = bytes.fromhex("488945e8488b45e8488d6508488b6d00c30f0b")
    for base, result in ((get, get + 31), (main, main + 34)):
        if data[base : base + 19] != prefix or data[
            base + 23 : base + 26
        ] != bytes.fromhex("488be0"):
            raise ValueError("unexpected Baseline prologue")
        if data[result : result + 19] != suffix:
            raise ValueError("unexpected Baseline epilogue")
    if (
        data[get + 26] != 0xB8
        or data[main + 26] != 0xE8
        or data[main + 31 : main + 34] != bytes.fromhex("0fb6c0")
    ):
        raise ValueError("unexpected Baseline call or conversion")
    value = unpack_from("<I", data, get + 27)[0]
    first = unpack_from("<I", data, call + 1)[0]
    back = unpack_from("<I", data, main + 27)[0]
    outer = unpack_from("<I", data, main + 19)[0]
    inner = unpack_from("<I", data, get + 19)[0]
    return (
        main,
        trap,
        f"""
abbrev baselineImmediate{index} : ℕ
baselineImmediate{index} = {value}

baselineValue{index} : baselineImmediate{index} ≡ 3
baselineValue{index} = refl

baselineMemory{index} : (m : ℕ → ℕ) (b s bp limit : ℕ)
  → b + sample{index}.size ≤ 18446744073709551616
  → s + 8 ≤ 9223372036854775808 → limit + 184 ≤ s → bp < 18446744073709551616
  → StackResult m s bp (b + {call + 5}) (b + {main + 31}) baselineImmediate{index}
baselineMemory{index} m b s bp limit fits low room word =
  stack_roundtrip m s bp (b + {call + 5}) (b + {main + 31}) baselineImmediate{index}
    omega low word omega omega omega

baselineTargets{index} : (b : ℕ) → b + sample{index}.size ≤ 18446744073709551616
  → (2147483648 ≤ {back})
    × (b + {main} + 31 + {back} ≡ b + {get} + 4294967296)
    × ({outer} < 2147483648)
    × (b + {main} + 23 + {outer} ≡ b + {trap})
    × ({inner} < 2147483648)
    × (b + {get} + 23 + {inner} ≡ b + {trap})
    × (b + {trap} + 3 ≤ 18446744073709551616)
baselineTargets{index} b fits = (omega, omega, omega, omega, omega, omega, omega)

abbrev frameCalls{index} : ℕ → ℕ → Type 0
frameCalls{index} b s =
  CallEdge (s + 8) (b + {call + 5}) {first} (b + {main})
    × CallEdge (s - 88) (b + {main + 31}) {back} (b + {get})

frameControl{index} : (b s : ℕ) → 184 ≤ s → b + sample{index}.size ≤ 2 ^ 47
  → frameCalls{index} b s
unfolding WindowsMapping.Frame.sign_extend
frameControl{index} b s room fits =
  (call_edge (s + 8) (b + {call + 5}) {first} (b + {main}) omega omega omega omega,
   call_edge (s - 88) (b + {main + 31}) {back} (b + {get}) omega omega omega omega)

abbrev outerNext{index} : ℕ → ℕ → ℕ → ℕ
outerNext{index} b s limit =
  cond (below_limit s 88 limit) (b + {main + 23} + {outer}) (b + {main + 23})

abbrev innerNext{index} : ℕ → ℕ → ℕ → ℕ
innerNext{index} b s limit =
  cond (below_limit s 184 limit) (b + {get + 23} + {inner}) (b + {get + 23})

outerTaken{index} : (b s limit : ℕ) → s + 8 ≤ 9223372036854775808
  → limit < 9223372036854775808 → s < limit + 88
  → outerNext{index} b s limit ≡ b + {trap}
outerTaken{index} b s limit low valid short =
  rw (guard_trap s 88 limit omega valid omega short) omega

innerTaken{index} : (b s limit : ℕ) → s + 8 ≤ 9223372036854775808
  → limit + 88 ≤ s → s < limit + 184
  → (outerNext{index} b s limit ≡ b + {main + 23})
    × (innerNext{index} b s limit ≡ b + {trap})
innerTaken{index} b s limit low enough short =
  (rw (guard_pass s 88 limit omega enough) refl,
   rw (guard_trap s 184 limit omega omega omega short) omega)

abbrev guardsPassed{index} : ℕ → ℕ → ℕ → Type 0
guardsPassed{index} b s limit =
  (outerNext{index} b s limit ≡ b + {main + 23})
    × (innerNext{index} b s limit ≡ b + {get + 23})

bothPass{index} : (b s limit : ℕ) → s + 8 ≤ 9223372036854775808
  → limit + 184 ≤ s → guardsPassed{index} b s limit
bothPass{index} b s limit low room =
  (rw (guard_pass s 88 limit omega omega) refl,
   rw (guard_pass s 184 limit omega room) refl)

baselineInnerTrap{index} : (s limit : ℕ) → s + 8 ≤ 9223372036854775808
  → 184 ≤ s → limit + 88 ≤ s → s < limit + 184
  → (limit ≤ s - 8 - 80)
    × (s - 8 - 80 - 8 - 8 - 80 < limit)
    × (limit < 9223372036854775808)
    × (s - 8 - 80 < 9223372036854775808)
baselineInnerTrap{index} s limit low nowrap outer inner = (omega, omega, omega, omega)

baselineOuterTrap{index} : (s limit : ℕ) → s + 8 ≤ 9223372036854775808
  → 88 ≤ s → limit ≤ s → s < limit + 88
  → (s - 8 - 80 < limit) × (limit < 9223372036854775808)
baselineOuterTrap{index} s limit low nowrap valid short = (omega, omega)

baselineFrames{index} : (s limit : ℕ) → s + 8 ≤ 9223372036854775808 → limit + 184 ≤ s
  → (limit ≤ s - 8 - 80)
    × (s - 8 - 80 < 9223372036854775808)
    × (limit ≤ s - 8 - 80 - 8 - 8 - 80)
    × (s - 8 - 80 - 8 - 8 - 80 < 9223372036854775808)
    × (s - 184 ≤ s - 104 - 24)
    × (s - 104 - 24 + 8 ≤ s - 104)
    × (s - 104 + 8 ≡ s - 96)
    × (s - 96 + 8 ≡ s - 8 - 80)
    × (s - 8 - 80 ≤ s - 8 - 24)
    × (s - 8 - 24 + 8 ≤ s - 8)
    × (s - 8 + 8 ≡ s)
baselineFrames{index} s limit low room =
  (omega, omega, omega, omega, omega, omega, omega, omega, omega, omega, omega)
""",
    )
