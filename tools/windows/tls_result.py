# Copyright 2026 TOS Network
"""Bind the local post-TlsAlloc startup sequence to the PE mapping model."""

from struct import unpack_from


def result_claims(data, slots, entry, writable, iat, size, index):
    exit_slots = [
        rva for rva, key in slots.items() if key == ("kernel32.dll", "ExitProcess")
    ]
    if len(exit_slots) != 1:
        raise ValueError("expected a unique kernel32.dll!ExitProcess import")
    if entry + 81 > writable:
        raise ValueError("TLS stores outside text")
    jump = unpack_from("<i", data, entry + 64)[0]
    failed = entry + 68 + jump
    if failed < entry + 81 or failed + 10 > writable:
        raise ValueError("invalid TLS failure destination")
    segments = tuple(
        tuple(data[entry + lo : entry + hi])
        for lo, hi in ((57, 59), (59, 62), (62, 68), (68, 72), (72, 81))
    )
    failure = tuple(data[failed : failed + 10])
    return f"""
returnBytes{index} : tls_return {jump} omega ≡ {segments}
returnBytes{index} = refl

failureBytes{index} : tls_failure ≡ {failure}
failureBytes{index} = refl

exitSlot{index} : ◌≡◌ {{A = ℕ}} {exit_slots[0]} {iat}
exitSlot{index} = refl

preservedReturn{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
    → (i : ℕ) → i < 24
    → resolve sample{index} (load sample{index} file blank) replacement ({entry + 57} + i) ≡ file ({entry + 57} + i)
preservedReturn{index} file blank replacement i small =
    resolved_text sample{index} file blank replacement ({entry + 57} + i) omega omega

preservedFailure{index} : {{A : Type 0}} (file : ℕ → A) (blank : A) (replacement : ℕ → A)
    → (i : ℕ) → i < 10
    → resolve sample{index} (load sample{index} file blank) replacement ({failed} + i) ≡ file ({failed} + i)
preservedFailure{index} file blank replacement i small =
    resolved_text sample{index} file blank replacement ({failed} + i) omega omega

failureTarget{index} : (base : ℕ) → base + {size} ≤ 18446744073709551616
    → (base + {entry} + 68 + {jump} ≡ base + {failed})
      × (base + {entry} + 81 ≤ base + {failed})
      × (base + {failed} + 9 < 18446744073709551616)
failureTarget{index} = tls_branch sample{index} {jump} {failed} refl omega omega

stores{index} : (base gs raw : ℕ)
    → base + {size} ≤ 18446744073709551616
    → gs + 5760 ≤ 18446744073709551616
    → normalized raw < 64
    → let slot = gs + 5248 + 8 * normalized raw in
      (base + {iat} - 8 ≡ base + {iat - 16} + 8)
      × (base + {iat} - 8 + 8 ≡ base + {iat})
      × (base + {iat} < 18446744073709551616)
      × (gs + 5248 ≤ slot)
      × (slot + 8 ≤ gs + 5760)
      × (slot + 7 < 18446744073709551616)
stores{index} base gs raw fits mapped small =
    tls_writes sample{index} {iat} base gs raw refl fits omega mapped small
"""
