# Rattle for Windows x64 · experimental compiler

Copyright 2026 TOS Network

This preview builds **unproved** programs. It has no proof checker and
issues no Windows executable verdict. Use it only for development.

Extract the entire archive to a fresh directory. In PowerShell, run these
commands from that directory. No WSL, Rust, Python or Visual Studio is
needed to build this example.

```powershell
.\build.ps1 .\example\src\main.rt .\bank.exe
.\bank.exe
.\build.ps1 .\example\src\main.rt .\base.exe -Baseline
.\base.exe
.\build.ps1 .\example\src\main.rt .\fast.exe -Optimize
.\fast.exe
```

All three runs should end with `total: 150.50`. The complete expected output
is in `example/expected.txt`. The default uses Dev. Use only one of `-Baseline` or `-Optimize`. Choose a new output path for each build.
Your program must declare `#![targets("x86_64-windows")]`. The script
compiles the seven standard library crates from the included sources.
The wrapper resolves your output path before switching to the kit
directory. It passes the bundled example and libraries as relative paths
so moving the kit preserves the example's executable bytes for each
build mode. Files outside the kit keep absolute source paths. Moving
those files can change embedded source locations and executable hashes.
Do not use commas in the installation or source paths.

VERSION records the source revision and compiler digest. SHA256SUMS
identifies the packaged files. Check the archive digest against a trusted
external record before use. A manifest inside the archive alone cannot
establish its origin. See LICENSE, NOTICE and the notices directory for
attribution and terms.
