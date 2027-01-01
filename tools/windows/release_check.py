# Copyright 2026 TOS Network
"""Bind the whole-allocation release path to the linked dispatch and IAT."""

from itertools import pairwise
from struct import unpack_from

from pe import check_image

# Positions relative to system_call. Split immediates out for cpu_word.
BLOCKS = {
    "gate": (188, 193, 197),
    "zero": (404, 406, 408),
    "stack": (627, 632, 637, 641, 646),
    "defer": (646, 654, 662, 666),
    "first": (666, 673, 677, 681, 686),
    "last": (686, 691, 695, 700),
    "end": (700, 703, 707, 710, 714, 715, 719, 724),
    "free": (724, 731, 735, 739, 743, 747),
    "query": (769, 777, 781, 783, 787, 791),
    "owner": (791, 796, 798, 801, 805, 809, 814, 818, 823),
}


def release_claims(data, dispatch, index):
    slots = check_image(data)
    iat = unpack_from("<I", data, 88 + 112 + 12 * 8)[0]
    for offset, name in ((16, "VirtualFree"), (24, "VirtualQuery")):
        if slots.get(iat + offset) != ("kernel32.dll", name):
            raise ValueError(f"unexpected release slot for {name}")
    claims = ""
    for name, offsets in BLOCKS.items():
        parts = tuple(
            data[dispatch + a]
            if b == a + 1
            else tuple(data[dispatch + a : dispatch + b])
            for a, b in pairwise(offsets)
        )
        claims += f"""
releaseBytes_{name}{index} : release_code_{name} ≡ {parts}
releaseBytes_{name}{index} = refl
"""
    return claims
