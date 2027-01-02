# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Check the x64 runtime's experimental unwind link and place its table."""

from dataclasses import dataclass
from hashlib import sha256
from struct import iter_unpack, pack, unpack_from

# Pin code, unwind descriptors and function ranges together. Checking only
# prologues misses changes to epilogues and alignment between functions.
LINK = "aa249f4f244398b7343b098e53914b0fae036fdb0466c4ec21a34f6eeb1dad96"


@dataclass(frozen=True)
class Frame:
    start: int
    end: int
    info: bytes
    # (instruction end, nonvolatile register or zero, stack bytes)
    steps: tuple


def prologue(code, info):
    """Decode only the operations emitted for this runtime. Reject gaps."""
    if len(info) < 4:
        raise ValueError("short unwind header")
    version, size, count, frame = info[:4]
    if (
        version != 1
        or frame
        or not count
        or not size
        or size >= len(code)
        or len(info) != 4 + 4 * ((count + 1) // 2)
    ):
        raise ValueError("unsupported unwind header")
    steps = []
    cursor = size
    i = 0
    while i < count:
        off, op = info[4 + 2 * i : 6 + 2 * i]
        i += 1
        if off != cursor or not off:
            raise ValueError("discontinuous prologue")
        flag, kind = divmod(op, 16)
        reg = 0
        if kind == 0 and flag in (3, 5, 6, 7, 12, 13, 14, 15):
            reg = flag
            alloc = 8
            ins = (b"\x41" if reg >= 8 else b"") + bytes([0x50 + reg % 8])
        else:
            if kind == 1 and flag == 0 and i < count:
                alloc = 8 * unpack_from("<H", info, 4 + 2 * i)[0]
                i += 1
                if alloc <= 128:
                    raise ValueError("noncanonical large allocation")
            elif kind == 2:
                alloc = 8 * (flag + 1)
            else:
                raise ValueError("unsupported unwind operation")
            if alloc == 8 and code[off - 1] == 0x50:
                ins = b"\x50"
            elif alloc < 128:
                ins = bytes((72, 131, 236, alloc))
            else:
                ins = bytes((72, 129, 236)) + pack("<I", alloc)
        cursor -= len(ins)
        if cursor < 0 or code[cursor:off] != ins:
            raise ValueError("unwind operation disagrees with code")
        steps.append((off, reg, alloc))
    if cursor:
        raise ValueError("missing prologue operation")
    return tuple(reversed(steps))


def frames(text, rows):
    if not rows or len(rows) % 12:
        raise ValueError("truncated function table")
    # lld merges .xdata into the tail of .text for this particular link.
    entries = list(iter_unpack("<III", rows))
    limit = min(rva for _, _, rva in entries) - 4096
    cursor = 0
    result = []
    infos = {}
    for a, b, c in entries:
        start, end, at = a - 4096, b - 4096, c - 4096
        if not cursor <= start < end <= limit or at % 4 or at + 4 > len(text):
            raise ValueError("invalid function range or unwind address")
        cursor = end
        length = 4 + 4 * ((text[at + 2] + 1) // 2)
        info = text[at : at + length]
        steps = prologue(text[start:end], info)
        infos[at] = len(info)
        result.append(Frame(start, end, info, steps))
    cursor = limit
    for at, length in sorted(infos.items()):
        if at != cursor:
            raise ValueError("unaccounted unwind bytes")
        cursor += length
    if cursor != len(text):
        raise ValueError("trailing unwind bytes")
    return text[:limit], result


def linked(data):
    """Read the two-section diagnostic PE. Never combine separate inputs."""
    if len(data) < 64 or data[:2] != b"MZ":
        raise ValueError("missing DOS header")
    pe = unpack_from("<I", data, 60)[0]
    opt = pe + 24
    if (
        pe < 64
        or opt + 320 > len(data)
        or data[pe : pe + 4] != b"PE\0\0"
        or unpack_from("<HH12xH", data, pe + 4) != (0x8664, 2, 240)
        or unpack_from("<H14xI", data, opt) != (0x20B, 4096)
        or unpack_from("<I", data, opt + 108)[0] != 16
    ):
        raise ValueError("unexpected x64 diagnostic link")
    parts = []
    end = opt + 320
    rva = 4096
    for i, (name, flags) in enumerate(
        ((b".text", 0x60000020), (b".pdata", 0x40000040))
    ):
        label, n, addr, raw, pos, bits = unpack_from(
            "<8s4I12xI", data, opt + 240 + 40 * i
        )
        if (
            label != name.ljust(8, b"\0")
            or bits != flags
            or addr != rva
            or not 0 < n <= raw
            or pos < end
            or pos + raw > len(data)
        ):
            raise ValueError("unexpected section layout")
        parts.append(data[pos : pos + n])
        end = pos + raw
        rva = addr + ((n + 4095) // 4096) * 4096
    if unpack_from("<II", data, opt + 136) != (addr, n):
        raise ValueError("unbound exception directory")
    text, rows = parts
    if sha256(pack("<II", len(text), len(rows)) + text + rows).hexdigest() != LINK:
        raise ValueError("unexpected runtime and unwind pair")
    return frames(text, rows)


def place(records, code_size, code_rva, table_rva):
    """Adapt OpenRattle c13226148c frames.rt:162-192. Share identical descriptors."""
    if (
        not records
        or table_rva % 4
        or not 0 < code_rva < code_rva + code_size <= table_rva
    ):
        raise ValueError("overlapping code and unwind table")
    size = 12 * len(records)
    rows = bytearray()
    infos = bytearray()
    shared = {}
    end = 0
    for frame in records:
        if not end <= frame.start < frame.end <= code_size:
            raise ValueError("bad placement order")
        end = frame.end
        if frame.info not in shared:
            shared[frame.info] = table_rva + size + len(infos)
            infos.extend(frame.info)
        if table_rva + size + len(infos) > 2**32:
            raise ValueError("unwind RVA overflow")
        rows.extend(
            pack(
                "<III", code_rva + frame.start, code_rva + frame.end, shared[frame.info]
            )
        )
    return rows + infos, size


TABLE = "515fbd7bda03e8a8b3664fdb6c15ed77050be9d79e0c0e5e1fc2dd2519ef05ea"


def source_table(code, records):
    """Generate the two relative domains from the same link as system_call."""
    data, size = place(records, len(code), 8192, 65536)
    if sha256(data).hexdigest() != TABLE:
        raise ValueError("unexpected unwind table")
    rows = [
        f"        ({a - 8192}, {b - 8192}, {c - 65536 - size}),"
        for a, b, c in iter_unpack("<III", data[:size])
    ]
    info = [
        "        " + ", ".join(str(n) for n in data[i : i + 16]) + ","
        for i in range(size, len(data), 16)
    ]
    return "\n".join(
        [
            "// Copyright 2026 TOS Network",
            "// SPDX-License-Identifier: Apache-2.0",
            "",
            "pub fn frame_rows() -> Vec<(u32, u32, u32)> {",
            "    vec![",
            *rows,
            "    ]",
            "}",
            "",
            "pub fn frame_info() -> Vec<u8> {",
            "    vec![",
            *info,
            "    ]",
            "}",
            "",
        ]
    )


def check_table(data, code, code_end, rows, info, rva):
    """Undo placement and match all rows and descriptor bytes to the checked link."""
    from build_runtime import DIGESTS

    if len(rows) != 564 or len(info) != 716:
        raise ValueError("unwind extent")
    # The first covered routine is allocation_of at dispatch + 769.
    dispatch = unpack_from("<I", rows)[0] - 769
    end = dispatch + 53212
    if (
        dispatch < code
        or end > code_end
        or sha256(data[dispatch:end]).hexdigest() != DIGESTS["system_call"]
    ):
        raise ValueError("expected one linked dispatch routine")
    normalized = bytearray()
    previous = dispatch
    for a, b, c in iter_unpack("<III", rows):
        if not previous <= a < b <= end or not rva <= c < rva + len(info) or c % 4:
            raise ValueError("unwind range")
        previous = b
        normalized.extend(
            pack(
                "<III",
                a - dispatch + 8192,
                b - dispatch + 8192,
                c - rva + 65536 + len(rows),
            )
        )
    if sha256(normalized + info).hexdigest() != TABLE:
        raise ValueError("unwind table")
