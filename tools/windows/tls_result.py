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

commit{index} : (mem : ℕ → ℕ) (base gs raw rbx : ℕ)
    → base + {size} ≤ 18446744073709551616
    → gs + 5760 ≤ 18446744073709551616
    → separate_teb sample{index} base gs → normalized raw < 64
    → (k : ℕ) → k < 8
    → let after = tls_mem little mem (base + {iat}) gs raw rbx in
      (tls_next (base + {entry}) {jump} raw ≡ base + {entry} + 81)
      × (after (base + {iat} - 8 + k) ≡ little (normalized raw) k)
      × (after (tls_slot gs raw + k) ≡ little rbx k)
commit{index} mem base gs raw rbx fits mapped sep small k valid =
    tls_commit little mem (base + {entry}) {jump} (base + {iat}) gs raw rbx small k valid
      (outside_teb sample{index} base gs raw (base + {iat} - 8 + k) sep small omega omega)

reject{index} : (mem : ℕ → ℕ) (base gs raw rbx : ℕ)
    → base + {size} ≤ 18446744073709551616 → 64 ≤ normalized raw
    → (tls_next (base + {entry}) {jump} raw ≡ base + {failed})
      × (tls_mem little mem (base + {iat}) gs raw rbx ≡ mem)
reject{index} mem base gs raw rbx fits large =
    let result = tls_reject little mem (base + {entry}) {jump} (base + {iat}) gs raw rbx large in
    (rw result.0 (failureTarget{index} base fits).0, result.1)

frame{index} : (mem : ℕ → ℕ) (base gs raw rbx i : ℕ)
    → separate_teb sample{index} base gs → normalized raw < 64
    → i < {size} → (i < {iat - 8}) ⊎ ({iat} ≤ i)
    → tls_mem little mem (base + {iat}) gs raw rbx (base + i) ≡ mem (base + i)
frame{index} mem base gs raw rbx i sep small hi apart =
    let addr : base + {iat} ≡ base + {iat - 16} + 16 = omega in
    rw addr (tls_image_frame sample{index} mem base gs raw rbx i sep small hi apart)
"""
