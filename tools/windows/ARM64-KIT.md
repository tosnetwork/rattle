# Rattle ARM64 Windows preview

Copyright 2026 TOS Network

This experimental command builds **unproved** programs on
native Windows ARM64. Keep the seven library directories beside the
compiler. Verify the ZIP digest against the build job before extraction.
From the extracted rattle-arm64-windows directory in PowerShell run

```powershell
./rattle.exe build --unproved --threads 4 --crate-name probe --output probe.exe probe=example/main.rt,core,std
if ($LASTEXITCODE) { throw 'Compilation failed' }
./probe.exe
$LASTEXITCODE
```

The program returns 42. The default mode is Dev. Add `--baseline` or
`-O3` after `build` to select Baseline or per-crate MIR optimization.
The archive contains no proof checker.
Its per-file hashes identify the files in this build. The build job and
the source revision remain trusted.
