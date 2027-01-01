# Copyright 2026 TOS Network
"""Structural checks for the experimental linker's x64 console images.

This only tests the layout used by codegen/targets/src/pe.rt. It does not
establish the semantics of any code, including runtime pointer fixups.
"""

from struct import unpack_from

PAGE = 4096
SECTIONS = [
    (b".rdata", 0x40000040),
    (b".text", 0x60000020),
    (b".data", 0xC0000040),
    (b".idata", 0xC0000040),
]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_image(data):
    require(len(data) >= PAGE and data[:2] == b"MZ", "DOS header")
    pe = unpack_from("<I", data, 60)[0]
    require(pe == 64 and data[pe : pe + 4] == b"PE\0\0", "PE signature")
    machine, count, timestamp, _, _, size, flags = unpack_from("<HHIIIHH", data, pe + 4)
    require(
        (machine, count, timestamp, size, flags) == (0x8664, 4, 0, 240, 0x22),
        "x64 COFF header",
    )
    opt = pe + 24
    require(unpack_from("<H", data, opt)[0] == 0x20B, "PE32+ magic")
    require(unpack_from("<H", data, opt + 68)[0] == 3, "console subsystem")
    require(unpack_from("<II", data, opt + 32) == (PAGE, PAGE), "alignment")
    require(unpack_from("<I", data, opt + 108)[0] == 16, "directory count")
    entry, code = unpack_from("<II", data, opt + 16)
    image_size, headers = unpack_from("<II", data, opt + 56)
    require(headers == PAGE, "header size")
    position = address = PAGE
    for i, (name, rights) in enumerate(SECTIONS):
        section = opt + size + 40 * i
        label, virtual, rva, length, offset = unpack_from("<8sIIII", data, section)
        require(label.rstrip(b"\0") == name, "section name")
        require(
            unpack_from("<I", data, section + 36)[0] == rights, "section permissions"
        )
        require((offset, rva) == (position, address), "noncontiguous sections")
        require(
            virtual % PAGE == length % PAGE == 0 and length <= virtual, "section extent"
        )
        if name != b".data":
            require(virtual == length, "unexpected zero fill")
        if name == b".text":
            require(code == rva and rva <= entry < rva + length, "entry point")
        position += length
        address += virtual
    require(position == len(data) and address == image_size, "file or image extent")
    directories = [unpack_from("<II", data, opt + 112 + 8 * i) for i in range(16)]
    for i, pair in enumerate(directories):
        if i not in (1, 12):
            require(pair == (0, 0), f"unexpected directory {i}")
    return check_imports(data[offset:], rva, directories[1], directories[12])


def check_imports(section, base, descriptors, table):
    require(section[:16] == bytes(16), "runtime cell")
    start, extent = descriptors
    first, size = table
    lookup = start + extent
    names = lookup + size
    require(first == base + 16 and first + size == start and size % 8 == 0, "IAT")
    require(
        extent >= 40 and extent % 20 == 0 and names < base + len(section),
        "imports extent",
    )
    require(
        section[first - base : start - base] == section[lookup - base : names - base],
        "IAT copy",
    )
    require(
        section[lookup - base - 20 : lookup - base] == bytes(20),
        "descriptor terminator",
    )

    def string_at(address):
        require(names <= address < base + len(section), "import name address")
        index = address - base
        end = section.find(b"\0", index)
        require(end > index, "import name")
        return section[index:end].decode("ascii")

    slots = {}
    cursor = 0
    for at in range(start - base, lookup - base - 20, 20):
        original, time, chain, dll, thunk = unpack_from("<5I", section, at)
        require(
            (original, time, chain, thunk) == (lookup + cursor, 0, 0, first + cursor),
            "import descriptor",
        )
        library = string_at(dll).lower()
        require(library.endswith(".dll"), "DLL name")
        previous = cursor
        while True:
            require(cursor < size, "unterminated import table")
            hint = unpack_from("<Q", section, first - base + cursor)[0]
            cursor += 8
            if hint == 0:
                break
            require(hint >= names and hint % 2 == 0, "import hint")
            slots[first + cursor - 8] = library, string_at(hint + 2)
        require(cursor > previous + 8, "empty DLL imports")
    require(cursor == size, "unused IAT slots")
    return slots
