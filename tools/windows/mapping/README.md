# Four-section Windows x64 image mapping

Copyright 2026 TOS Network

This is a partial model of the console layout in
[proposal 1704](https://github.com/anthropics/rattle/blob/5cb489f86809b923fb2d2fa3ad480b9d547190c9/rattle/compiler/backend/codegen/targets/src/pe.rt).
The model treats file contents as a function from byte offsets to cells.
AnTT proves the following properties for every layout satisfying the
inequalities in [Layout](src/Lib.antt).

- Text reads the file at the same offset. Every text offset lies in the file.
- The virtual tail of writable data reads the supplied zero cell.
- Import cells read their own raw range after the file-backed data.
- At any base where the image fits in the 64-bit address space, the entry
  address fits and reads the linked entry cell.
- Replacing any or all import cells leaves all text cells unchanged.

## Checking

Use an exported tree with regular files or a checkout with working symlinks.
Run from the repository root. Substitute the path of the trusted AnTT binary.
The model alone needs no experimental compiler.

```powershell
$env:MAPPING_ANTT = 'C:\checker\antt\target\debug\antt.exe'
& $env:MAPPING_ANTT check --no-cache tools/windows/mapping/src
python -m unittest discover -s tools/windows -p test_mapping.py -v
python tools/windows/check_mapping.py --antt $env:MAPPING_ANTT bank.exe rattle.exe
```

The tests use a synthetic, non-executable layout. The proof pair runs only
when MAPPING_ANTT is set. Changing the preferred base so that the image
would cross the address limit must fail in AnTT even when structural
checks pass.

The optional last command reads local images without executing them.
It checks the expected PE profile, then generates decimal instances
for file size, import address table bounds, preferred entry address and
preservation of the entry cell. It creates a temporary project under
tools/windows, checks it without cache and prints the digest of each
input snapshot only on success.

## Trust boundary

Trust the Python field extraction and structural checks, the AnTT kernel
and the native nat extension. The SHA-256 labels record inputs outside
the theorem. The model assumes the specified copying, zero fill and
confinement of import writes. It does not derive these facts from the
Windows loader. It does not cover runtime pointer fixups, instruction
semantics, actual DLL behavior, machine code correctness or MIR contracts.
Many instruction changes preserve all layout properties. No executable
verdict is produced.
