# Copyright 2026 TOS Network
"""Structural checks for the experimental linker's x64 console images.

This only tests the layout used by codegen/targets/src/pe.rt. It does not
establish the semantics of any code, including runtime pointer fixups.
"""

from struct import pack, unpack_from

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


MANIFEST = (
    b"<assembly xmlns='urn:schemas-microsoft-com:asm.v1' manifestVersion='1.0'>"
    b"<application xmlns='urn:schemas-microsoft-com:asm.v3'><windowsSettings>"
    b"<longPathAware xmlns='http://schemas.microsoft.com/SMI/2016/WindowsSettings'>"
    b"true</longPathAware></windowsSettings></application></assembly>"
)


def check_manifest(section, base, directory):
    entries = b"".join(
        pack("<14xHII", 1, key, target)
        for key, target in ((24, 0x80000018), (1, 0x80000030), (0, 72))
    )
    payload = entries + pack("<4I", base + 88, len(MANIFEST), 0, 0) + MANIFEST
    require(directory == (base, len(payload)), "resource directory")
    require(section == payload.ljust(PAGE, b"\0"), "manifest resource")


def check_image(data, *, require_manifest=False, require_unwind=False):
    require(len(data) >= PAGE and data[:2] == b"MZ", "DOS header")
    pe = unpack_from("<I", data, 60)[0]
    require(pe == 64 and data[pe : pe + 4] == b"PE\0\0", "PE signature")
    machine, count, timestamp, _, _, size, flags = unpack_from("<HHIIIHH", data, pe + 4)
    require(
        (machine, timestamp, size, flags) == (0x8664, 0, 240, 0x22)
        and count in (4, 5, 7),
        "x64 COFF header",
    )
    # The external seed still emits the four-section first stage.
    require(not require_manifest or count >= 5, "missing manifest")
    require(not require_unwind or count == 7, "missing runtime unwind sections")
    opt = pe + 24
    require(unpack_from("<H", data, opt)[0] == 0x20B, "PE32+ magic")
    require(unpack_from("<H", data, opt + 68)[0] == 3, "console subsystem")
    require(unpack_from("<II", data, opt + 32) == (PAGE, PAGE), "alignment")
    require(unpack_from("<I", data, opt + 108)[0] == 16, "directory count")
    entry, code = unpack_from("<II", data, opt + 16)
    image_size, headers = unpack_from("<II", data, opt + 56)
    require(headers == PAGE, "header size")
    position = address = PAGE
    code_end = 0
    sections = SECTIONS + ([(b".rsrc", 0x40000040)] if count >= 5 else [])
    if count == 7:
        sections += [(b".pdata", 0x40000040), (b".xdata", 0x40000040)]
    directories = [unpack_from("<II", data, opt + 112 + 8 * i) for i in range(16)]
    for i, (name, rights) in enumerate(sections):
        section = opt + size + 40 * i
        label, virtual, rva, length, offset = unpack_from("<8sIIII", data, section)
        require(label.rstrip(b"\0") == name, "section name")
        require(
            unpack_from("<I", data, section + 36)[0] == rights, "section permissions"
        )
        require((offset, rva) == (position, address), "noncontiguous sections")
        if name in (b".pdata", b".xdata"):
            from unwind import check_table

            require(
                length == PAGE and virtual <= length and offset + length <= len(data),
                "unwind extent",
            )
            require(not any(data[offset + virtual : offset + length]), "unwind padding")
            if name == b".pdata":
                require(directories[3] == (rva, virtual), "exception directory")
                rows = data[offset : offset + virtual]
            else:
                check_table(
                    data, code, code_end, rows, data[offset : offset + virtual], rva
                )
            position += PAGE
            address += PAGE
            continue
        require(
            virtual % PAGE == length % PAGE == 0 and length <= virtual, "section extent"
        )
        if name != b".data":
            require(virtual == length, "unexpected zero fill")
        if name == b".text":
            code_end = rva + length
            require(code == rva and rva <= entry < rva + length, "entry point")
        if name == b".idata":
            imports = data[offset : offset + length]
            imports_rva = rva
        if name == b".rsrc":
            require(length == PAGE, "resource extent")
            check_manifest(data[offset : offset + length], rva, directories[2])
        position += length
        address += virtual
    require(position == len(data) and address == image_size, "file or image extent")
    for i, pair in enumerate(directories):
        if (
            i not in (1, 12)
            and not (count >= 5 and i == 2)
            and not (count == 7 and i == 3)
        ):
            require(pair == (0, 0), f"unexpected directory {i}")
    return check_imports(imports, imports_rva, directories[1], directories[12])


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
