# Copyright 2026 TOS Network
"""Bind the whole-allocation release path to the linked dispatch and IAT."""

from itertools import pairwise
from struct import unpack_from

from pe import check_image

# Positions relative to system_call. Split immediates out for cpu_word.
BLOCKS = {
    "switch": (0, 6, 10, 15, 19, 25, 29, 34, 39, 44),
    "exit_gate": (260, 265, 269),
    "gate": (188, 193, 197),
    "zero": (404, 406, 408),
    "stack": (627, 632, 637, 641, 646),
    "defer": (646, 654, 662, 666),
    "first": (666, 673, 677, 681, 686),
    "last": (686, 691, 695, 700),
    "end": (700, 703, 707, 710, 714, 715, 719, 724),
    "free": (724, 731, 735, 739, 743, 747),
    "fallback": (747, 752, 757, 760, 764, 765, 769),
    "query": (769, 777, 781, 783, 787, 791),
    "owner": (791, 796, 798, 801, 805, 809, 814, 818, 823),
    "advice": (823, 828, 832, 833, 837, 838, 842, 843, 847),
    "walk": (847, 851, 858, 863),
    "lookup": (863, 870, 874, 876, 880, 884, 889),
    "clip": (889, 893, 897, 901, 905, 908, 912),
    "state": (912, 915, 919, 923, 925),
    "drop": (925, 934, 936, 940, 944, 948),
    "commit": (948, 957, 959, 963, 965, 969, 973),
    "advance": (973, 976, 978, 983),
    "child": (1418, 1422, 1426, 1432, 1437, 1442, 1450, 1455, 1459),
    "pending": (1530, 1534, 1538, 1541, 1546),
    "dispose": (1546, 1550, 1554, 1558, 1562),
    "retry": (1562, 1566, 1570, 1577, 1580, 1584),
    "terminate": (1584, 1588, 1592, 1594),
}


def release_claims(data, dispatch, index):
    slots = check_image(data)
    iat = unpack_from("<I", data, 88 + 112 + 12 * 8)[0]
    for offset, name in ((16, "VirtualFree"), (24, "VirtualQuery"), (40, "ExitThread")):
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
