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
    "advice_gate": (233, 238, 242),
    "advice": (823, 828, 832, 833, 837, 838, 842, 847, 851, 852, 856),
    "walk": (856, 860, 867, 872),
    "lookup": (872, 879, 883, 885, 889, 893, 898),
    "clip": (898, 902, 906, 910, 914, 917, 921),
    "state": (921, 924, 928, 932, 934),
    "drop": (934, 943, 945, 949, 953, 957),
    "commit": (957, 966, 968, 972, 974, 978, 982),
    "recommit": (982, 987, 989),
    "advance": (989, 992, 994, 999),
    "child": (1434, 1438, 1442, 1448, 1453, 1458, 1466, 1471, 1475),
    "pending": (1546, 1550, 1554, 1557, 1562),
    "dispose": (1562, 1566, 1570, 1574, 1578),
    "retry": (1578, 1582, 1586, 1593, 1596, 1600),
    "terminate": (1600, 1604, 1608, 1610),
}


def release_claims(data, dispatch, index):
    slots = check_image(data)
    iat = unpack_from("<I", data, 88 + 112 + 12 * 8)[0]
    for offset, name in (
        (8, "VirtualAlloc"),
        (16, "VirtualFree"),
        (24, "VirtualQuery"),
        (40, "ExitThread"),
    ):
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
