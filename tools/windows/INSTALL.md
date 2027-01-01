# Windows x64 preview installation

Copyright 2026 TOS Network

Use a trusted copy of `install-preview.ps1` and an experimental
`rattle-x64-windows.zip` from a trusted build. Get its SHA-256 digest
independently of the archive. The installer cannot authenticate a digest
supplied by an untrusted party. The preview compiler builds unproved programs.

In a native x64 Windows PowerShell 5.1 session, set `$expected` to the
64 hexadecimal digits from the trusted build record. Use an existing
parent and a new installation directory. Avoid commas and keep paths short.

```powershell
$ErrorActionPreference = 'Stop'
$kit = Join-Path $env:LOCALAPPDATA 'Rattle preview'
.\install-preview.ps1 -Archive .\rattle-x64-windows.zip -Sha256 $expected -Destination $kit
```

The installer checks the archive before extraction, checks the file list
and digests in a temporary directory and moves the installation into place
only after successful checks. It never runs the compiler. For a check
without installing, replace `-Destination $kit` with `-VerifyOnly`.
No PATH or registry changes are made. Keep personal sources outside the
installation directory.

## Fresh host acceptance

On a separate x64 Windows machine, copy only the trusted installer and
archive. Use the digest from the build record. Install as above, then
run from a new, empty working directory without the build tools on PATH.

```powershell
$oldPath = $env:PATH
try {
    $env:PATH = "$env:SystemRoot\System32"
    foreach ($mode in 'dev','baseline','optimized') {
        $output = Join-Path $PWD "$mode.exe"
        $options = @{}
        if ($mode -eq 'baseline') { $options.Baseline = $true }
        if ($mode -eq 'optimized') { $options.Optimize = $true }
        & "$kit\build.ps1" "$kit\example\src\main.rt" $output @options
        if ($LASTEXITCODE -ne 0) { throw 'Compilation failed' }
        $lines = & $output
        if ($LASTEXITCODE -ne 0 -or ($lines -join "`n") -cne ((Get-Content "$kit\example\expected.txt") -join "`n")) {
            throw "Unexpected result in $mode"
        }
    }
} finally { $env:PATH = $oldPath }
```

Record the OS version, compiler and archive digests and all three results.
The installer unit tests use inert files. The native bootstrap job installs
the freshly built compiler and tests all three modes on the build host. It does not
establish that a real compiler ran on an independent host.
