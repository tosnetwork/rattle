# Copyright 2026 TOS Network
"""Identify the three outgoing adapters in the x64 MSVC test fixture."""

import hashlib
import re
from struct import unpack_from

from pe import require

# lea r12,[rip+disp32], mov r13,rsp, mov ebx,imm32, call rel32.
CALL = re.compile(rb"\x4c\x8d\x25....\x4c\x8b\xec\xbb....\xe8....", re.DOTALL)
# CALL_FOREIGN in 5cb489f86 compiler/backend/abi/ffi/targets/src/windows_code.rt
BRIDGE = "3cf8bc9d5c5d86c35121d4a13eff1d62dad5787ff21db6af712068695f3868ad"
# transform receives a hidden result pointer. invoke has two callbacks
# but the caller must still reserve the four register home slots.
WORDS = {"mixed": 6, "transform": 6, "invoke": 4}


def frames(data, slots, text, end, imports, index):
    def target(at):
        return at + 4 + unpack_from("<i", data, at)[0]

    seen = set()
    claims = []
    for match in CALL.finditer(data, text, end):
        at = match.start()
        thunk = target(at + 3)
        bridge = target(at + 16)
        require(text <= bridge and bridge + 141 <= end, "bridge extent")
        require(
            data[bridge : bridge + 3] == bytes.fromhex("488d0d")
            and target(bridge + 3) == imports
            and hashlib.sha256(data[bridge + 7 : bridge + 141]).hexdigest() == BRIDGE,
            "foreign call adapter",
        )
        require(text <= thunk and thunk + 16 <= end, "thunk extent")
        require(
            data[thunk : thunk + 3] == bytes.fromhex("488d05")
            and target(thunk + 3) == imports
            and data[thunk + 7 : thunk + 10] == bytes.fromhex("488b80")
            and data[thunk + 14 : thunk + 16] == bytes.fromhex("ffe0"),
            "import thunk",
        )
        slot = imports + unpack_from("<i", data, thunk + 10)[0]
        dll, name = slots.get(slot, (None, None))
        require(dll == "calls.dll" and name in WORDS and name not in seen, "ABI import")
        seen.add(name)
        count = WORDS[name]
        actual = unpack_from("<I", data, at + 11)[0]
        claims.append(f"""
frame_{name}{index} : Frame {count} {count // 2}
frame_{name}{index} = call_frame {actual} {count // 2} omega refl
""")
    require(seen == WORDS.keys(), "missing ABI calls")
    return "".join(claims)
