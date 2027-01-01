# Copyright 2026 TOS Network
"""Inputs shared by the linked selector check and the Windows API probe."""

# mmap flags, byte length, expected VirtualAlloc flags
CASES = (
    (34, 2097135, 0x3000),
    (34, 2097136, 0x103000),
    (34, 4194303, 0x103000),
    (34, 4194304, 0x3000),
    (0x20022, 2097136, 0x3000),
)


def selector_checks():
    return "".join(
        f"\nprobe{i} : heap_request {flags} {size} ≡ {kind}\nprobe{i} = refl\n"
        for i, (flags, size, kind) in enumerate(CASES)
    )
