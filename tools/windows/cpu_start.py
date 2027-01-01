# Copyright 2026 TOS Network
"""Bind the processor checks and main stack setup to linked bytes."""

from itertools import pairwise

# Group immediate operands separately so the proof can share masks with
# the predicate and compute branch displacements from the destination.
BLOCKS = {
    "top": (81, 93, 97),
    "one": (97, 106, 110, 112, 116, 118, 122),
    "state": (122, 135, 139),
    "seven": (139, 150, 154, 156, 160, 162, 166),
    "ext": (166, 175, 179, 181, 185),
    "ready": (185, 188, 193, 200),
    "allocate": (200, 203, 207, 213, 219, 223),
    "allocated": (223, 228, 232),
    "limits": (232, 238, 242, 246, 250, 255),
    "old": (659, 664, 668),
}


def cpu_claims(data, slots, entry, writable, iat, size, index):
    if entry + 946 > writable:
        raise ValueError("processor checks outside text")
    failure = tuple(data[entry + 936 : entry + 946])
    claims = f"""
stackFailure{index} : tls_failure ≡ {failure}
stackFailure{index} = refl
"""
    for name, offsets in BLOCKS.items():
        parts = tuple(
            tuple(data[entry + lo : entry + hi]) for lo, hi in pairwise(offsets)
        )
        claims += f"""
cpuBytes_{name}{index} : cpu_{name} ≡ {parts}
cpuBytes_{name}{index} = refl
"""
    for name, offset in (
        ("SetErrorMode", 144),
        ("GetStdHandle", 80),
        ("VirtualAlloc", 8),
    ):
        matches = [rva for rva, key in slots.items() if key == ("kernel32.dll", name)]
        if len(matches) != 1:
            raise ValueError(f"expected a unique kernel32.dll!{name} import")
        claims += f"""
cpuSlot{name}{index} : ◌≡◌ {{A = ℕ}} {matches[0]} ({iat} + {offset})
cpuSlot{name}{index} = refl

cpuImport{name}{index} : (mem : ℕ → ℕ) (base gs raw rbx k : ℕ)
    → separate_teb sample{index} base gs → normalized raw < 64 → k < 8
    → tls_mem little mem (base + {iat}) gs raw rbx (base + ({iat + offset} + k))
      ≡ mem (base + ({iat + offset} + k))
cpuImport{name}{index} mem base gs raw rbx k sep small byte =
    frame{index} mem base gs raw rbx ({iat + offset} + k) sep small omega (inr omega)
"""
    return (
        claims
        + f"""
cpuText{index} : (file replacement : ℕ → ℕ) (blank base gs raw rbx i : ℕ)
    → separate_teb sample{index} base gs → normalized raw < 64
    → 81 ≤ i → i < 946
    → let mem = λ (addr : ℕ). resolve sample{index} (load sample{index} file blank) replacement (addr - base) in
      tls_mem little mem (base + {iat}) gs raw rbx (base + ({entry} + i)) ≡ file ({entry} + i)
cpuText{index} file replacement blank base gs raw rbx i sep small lo hi =
    let mem = λ (addr : ℕ). resolve sample{index} (load sample{index} file blank) replacement (addr - base) in
    let rel : base + ({entry} + i) - base ≡ {entry} + i = omega in
    rw (frame{index} mem base gs raw rbx ({entry} + i) sep small omega (inl omega), rel)
      (resolved_text sample{index} file blank replacement ({entry} + i) omega omega)

cpuBounds{index} : (base : ℕ) → base + {size} ≤ 18446744073709551616
    → base + {entry} + 945 < 18446744073709551616
cpuBounds{index} base fits = omega
"""
    )
