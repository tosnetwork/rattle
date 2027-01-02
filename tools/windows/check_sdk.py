# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Generate x64 SDK checks from the runtime's C calls and linker imports."""

import re
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def generate(table, runtime, assembly):
    dlls = re.search(r"WINDOWS_DLLS: .*? = &\[([^\]]+)\];", table)
    imports = re.search(r"WINDOWS_IMPORTS: .*? = &\[\n(.*?)\];", table, re.DOTALL)
    if not dlls or not imports:
        raise ValueError("missing Windows import table")
    names = []
    for item in dlls[1].split(", "):
        if not re.fullmatch(r'"[a-zA-Z0-9-]+\.dll"', item):
            raise ValueError(f"unexpected DLL: {item}")
        names.append(item)
    exports = {}
    for row in imports[1].splitlines():
        entry = re.fullmatch(r'    \(([0-9]+), "(\w+)"\),', row)
        if not entry or int(entry[1]) >= len(names) or entry[2] in exports:
            raise ValueError(f"unexpected import: {row}")
        exports[entry[2]] = names[int(entry[1])]
    if not exports or set(names) != set(exports.values()):
        raise ValueError("missing DLL imports")

    # Include the exact scalar and function pointer declarations. The shared
    # fn_SRWLock and fn_SetConsoleCP aliases each serve multiple API names.
    aliases = re.findall(r"^typedef [^;()]+;", runtime, re.MULTILINE)
    signatures = {
        match[1]: match[0]
        for match in re.finditer(
            r"^typedef [^;()]+\(API \*(fn_\w+)\)\([^;]*\);", runtime, re.MULTILINE
        )
    }
    calls = re.findall(r"\bCALL\s*\(\s*(fn_\w+),\s*(\w+)\)", runtime)
    if not calls or len(calls) != len(re.findall(r"\bCALL\s*\(", runtime)) - 1:
        raise ValueError("unparsed Windows call")
    used = {name for _, name in calls} | set(re.findall(r"\bIAT_(\w+)", assembly))
    if used != set(exports):
        raise ValueError(f"unmatched imports: {sorted(used ^ set(exports))}")
    lines = ["namespace runtime {", *aliases]
    for alias in sorted({alias for alias, _ in calls}):
        if alias not in signatures:
            raise ValueError(f"missing signature: {alias}")
        lines.append(signatures[alias])
    lines.append("}")
    for alias, name in sorted(set(calls)):
        lines.append(
            f'static_assert(matches(runtime::{alias}{{}}, &::{name}), "{name}");'
        )
    lines.append("int main() {")
    for name, dll in exports.items():
        lines.append(f'  if (!exported({dll}, "{name}")) return 1;')
    lines.append(
        f'  std::printf("Checked {len(set(calls))} signatures and {len(exports)} exports\\n");'
    )
    lines.append("}")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    table = HERE / "port/rattle/compiler/backend/object/src/windows.rt"
    runtime = HERE / "runtime"
    Path(sys.argv[1]).write_text(
        generate(
            table.read_text(encoding="utf-8"),
            (runtime / "emu.c").read_text(encoding="utf-8"),
            "\n".join(
                (runtime / name).read_text(encoding="utf-8")
                for name in ("prestart.S", "dispatch.S")
            ),
        ),
        encoding="utf-8",
    )
