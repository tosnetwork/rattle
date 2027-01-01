# Copyright 2026 TOS Network
"""Replay vacant.rt segment acquisition on native Windows."""

import ctypes
from time import perf_counter

kernel = ctypes.WinDLL("kernel32", use_last_error=True)
reserve = kernel.VirtualAlloc
reserve.restype = ctypes.c_void_p
reserve.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32, ctypes.c_uint32)
release = kernel.VirtualFree
release.argtypes = (ctypes.c_void_p, ctypes.c_size_t, ctypes.c_uint32)
SEGMENT = 1 << 21
EXTENT = SEGMENT - 16


def measure(flags):
    calls = 0
    held = {}

    def fresh(size):
        nonlocal calls
        calls += 1
        base = reserve(None, size, flags, 4)
        if not base:
            raise ctypes.WinError(ctypes.get_last_error())
        held[base] = (size + 4095) & -4096
        return base

    def drop(base):
        if not release(base, 0, 0x8000):
            raise ctypes.WinError(ctypes.get_last_error())
        del held[base]

    def aligned(size):
        base = fresh(size)
        excess = base % SEGMENT
        if excess:
            drop(base)
            base = fresh(size + excess)
            if base % SEGMENT:
                drop(base)
                return None
        return base

    def take(size):
        base = aligned(size)
        if not base:
            filler = fresh(EXTENT)
            base = aligned(size)
            drop(filler)
        if not base:
            base = fresh(SEGMENT + size)
        return (base + SEGMENT - 1) & -SEGMENT

    start = perf_counter()
    try:
        parts = set()
        for i in range(32):
            base = take(EXTENT if i < 2 else SEGMENT)
            parts.update(range(base >> 19, (base >> 19) + 4))
        elapsed = perf_counter() - start
        followed = sum(part + 1 in parts for part in parts)
        print(
            hex(flags),
            calls,
            "allocations",
            sum(held.values()) // 1024,
            "KiB",
            followed,
            "adjacent of",
            len(parts),
            round(elapsed * 1000, 3),
            "ms",
        )
        return followed * 4 > len(parts) * 3
    finally:
        for base in list(held):
            drop(base)


if __name__ == "__main__":
    for _ in range(3):
        measure(0x3000)
        if not measure(0x103000):
            raise SystemExit("sparse top-down layout")
