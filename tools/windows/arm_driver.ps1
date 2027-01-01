# Copyright 2026 TOS Network
#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Checker,
    [switch]$Link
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
Push-Location -LiteralPath $win
try {
    $result = & ./stage0/TestCompilerCrate.ps1 driver -MirOnly:(!$Link) -Checker $checkerPath `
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
    if ($Link) {
        if ($result.Backend -cne 'LLVM') { throw 'Expected LLVM driver' }
        $driver = (Resolve-Path -LiteralPath $result.Executable).Path
        . "$PSScriptRoot/arm_image.ps1"
        Assert-ArmExecutable $driver
        $test = (New-Item -ItemType Directory -Path "$win/build/driver-probe").FullName
        $manifest = "$test/manifest.txt"
        Set-Content -LiteralPath $manifest -Encoding utf8NoBOM -Value 'sample|examples/stage0.rt|program|'
        & $driver $manifest $test
        $bytes = [IO.File]::ReadAllBytes("$test/sample.mir")
        $offset = 0
        while ($offset -lt $bytes.Length) {
            if ($bytes.Length - $offset -lt 8) { throw 'Truncated unit length' }
            $size = [BitConverter]::ToUInt64($bytes, $offset)
            $offset += 8
            if (!$size -or $size -gt ($bytes.Length - $offset)) { throw 'Invalid unit size' }
            $offset += [int]$size
        }
        if (!$offset) { throw 'Empty sample MIR' }
        Write-Host "Native driver SHA256 $((Get-FileHash -LiteralPath $driver).Hash), sample MIR $offset bytes"
    }
} finally {
    Pop-Location
}
