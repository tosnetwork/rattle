# Copyright 2026 TOS Network
#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Checker
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$PSNativeCommandUseErrorActionPreference = $true
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
if (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'Arm64') {
    throw 'Requires native ARM64 Windows'
}
$win = (Resolve-Path -LiteralPath "$Root/rattle/windows-arm64").Path
$checkerPath = (Resolve-Path -LiteralPath $Checker).Path
# Exercise the same core text methods before spending hours staging the compiler.
$probe = & "$win/Stage0.ps1" "$PSScriptRoot/arm_trim.rt" -Backend LLVM -Runtime -Collections -Staged `
    -Checker $checkerPath -MemoryGiB 8 -ArenaNodes 48000000 -MirOnly -Directory "$win/build/trim-probe"
if (@($probe).Count -ne 1 -or $probe.Target -cne 'aarch64-windows' -or
    !(Test-Path -LiteralPath $probe.Mir -PathType Leaf)) {
    throw 'Expected an ARM64 Windows trim probe'
}
Push-Location -LiteralPath $win
try {
    $result = & ./stage0/TestCompilerCrate.ps1 driver -MirOnly -Checker $checkerPath `
        -BatchesPerCheck 8 -StageCache ./build/compiler-cache -ModuleCache ./build/checker-cache
    if (@($result).Count -ne 1 -or $result.Target -cne 'aarch64-windows') {
        throw 'Expected a single ARM64 Windows driver result'
    }
    $mir = Get-Item -LiteralPath $result.Mir
    if ($mir.Name -cne 'rattle-build.mir') { throw 'Unexpected driver output' }
    $reader = [IO.File]::OpenText($mir.FullName)
    try {
        if ($reader.ReadLine() -cne '-- target aarch64-windows' -or $reader.Peek() -lt 0) {
            throw 'Expected ARM64 Windows MIR with a nonempty function list'
        }
    } finally {
        $reader.Dispose()
    }
    $suffix = [Text.Encoding]::UTF8.GetBytes(" ∷ []`n")
    $file = $mir.OpenRead()
    try {
        [void]$file.Seek(-$suffix.Length, [IO.SeekOrigin]::End)
        foreach ($byte in $suffix) {
            if ($file.ReadByte() -ne $byte) { throw 'Missing final MIR list element' }
        }
    } finally {
        $file.Dispose()
    }
    $digest = (Get-FileHash -LiteralPath $mir.FullName -Algorithm SHA256).Hash
    Write-Host "Driver MIR $($mir.Length) bytes SHA256 $digest"
} finally {
    Pop-Location
}
