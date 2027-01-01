# Copyright 2026 TOS Network
# Run after arm_sample.ps1 on the same disposable tree.
#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Checker,
    [switch]$Native
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$Root = (Resolve-Path $Root).Path
$Checker = (Resolve-Path $Checker).Path
$hostTriple = rustc --print host-tuple
$target = 'aarch64-pc-windows-msvc'
if ($Native -and (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'Arm64' -or $hostTriple -cne $target)) {
    throw 'Native ARM64 Windows and Rust required'
}
$linker = "$(rustc --print sysroot)/lib/rustlib/$hostTriple/bin/rust-lld"
if ($IsWindows) { $linker += '.exe' }
$win = "$Root/rattle/windows-arm64"
$out = "$win/build/output"
New-Item -ItemType Directory $out | Out-Null
@'
LIBRARY kernel32.dll
EXPORTS
GetStdHandle
WriteFile
ExitProcess
'@ | Set-Content "$out/kernel32.def" -Encoding ascii
& $linker -flavor link /lib /machine:arm64 "/def:$out/kernel32.def" "/out:$out/kernel32.lib"
# The imported adapter accepts a one-based message number and exits 256 on error.
@'
.text
.globl start
start:
    sub sp, sp, #16
    bl entry
    str w0, [sp]
    mov w0, #1
    bl write_message
    ldr w0, [sp]
    add sp, sp, #16
    bl ExitProcess
    brk #0
'@ | Set-Content "$out/output.s" -Encoding ascii
Get-Content "$win/build/demo/sample.s","$win/frontend/write.s" | Add-Content "$out/output.s" -Encoding ascii
'.byte 3, 52, 50, 10' | Add-Content "$out/output.s" -Encoding ascii
@'
#![no_std]
core::arch::global_asm!(include_str!("output.s"), options(raw));
'@ | Set-Content "$out/emit.rs" -Encoding ascii
& rustc --edition 2024 --target $target --crate-type lib --emit obj "$out/emit.rs" -o "$out/output.obj"
$exe = "$out/output.exe"
& $linker -flavor link /machine:arm64 /entry:start /subsystem:console /nodefaultlib /timestamp:0 "/out:$exe" "$out/output.obj" "$out/kernel32.lib"

. "$Root/arm64-model/arm64-run/Image.ps1"
$bytes = [IO.File]::ReadAllBytes($exe)
$digest = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes))
$image = Read-Arm64Image $bytes
$proof = "$Root/arm64-model/build/output"
New-Item -ItemType Directory "$proof/src" | Out-Null
Copy-Item "$Root/arm64-model/build/check/antt-project.json" "$proof/antt-project.json"
# Output is a leading 1 byte followed by the bytes written, in order.
$claim = @"
from Prim.Native.Nat use ℕ
from std.Path use refl, ◌≡◌
from std.List use [], ◌∷◌
from win64 use Image, execute

abbrev image : Image
image = $image

abbrev observe : ℕ → ℕ × ℕ × ℕ × ℕ
observe mode =
    let r = execute 4096 image mode in
    (r.0, r.1, r.2, r.6)

pub success : observe 0 ≡ (0, 18446744073709551368, 42, 20197898)
success = refl

pub failed : observe 1 ≡ (0, 18446744073709551368, 256, 1)
failed = refl

pub short : observe 2 ≡ (0, 18446744073709551368, 256, 78898)
short = refl
"@
[IO.File]::WriteAllText("$proof/src/Lib.antt", $claim.ReplaceLineEndings("`n") + "`n")
& $Checker check --no-cache -j 2 "$proof/src"
Write-Host "Modeled success, failed and short writes for $digest"

# Mutate only the last byte of the message in memory. The code, imports,
# and first two bytes (the short write) stay the same.
$edited = $bytes.Clone()
$ascii = [Text.Encoding]::ASCII.GetString($edited)
$needle = [string][char]3 + "42`n"
$offset = $ascii.IndexOf($needle, [StringComparison]::Ordinal)
if ($offset -lt 0 -or $ascii.LastIndexOf($needle, [StringComparison]::Ordinal) -ne $offset) {
    throw 'Expected exactly one output record'
}
$edited[$offset + 3] = 33
$changed = Read-Arm64Image $edited
if ($image -ceq $changed) { throw 'Message change missing from extracted image' }
$path = "$proof/src/Lib.antt"
$original = [IO.File]::ReadAllText($path)
try {
    [IO.File]::WriteAllText($path, $original.Replace($image.ReplaceLineEndings("`n"), $changed.ReplaceLineEndings("`n")))
    $PSNativeCommandUseErrorActionPreference = $false
    $diagnostic = & $Checker check --no-cache -j 2 "$proof/src" 2>&1 | Out-String
    if ($LASTEXITCODE -ne 1 -or $diagnostic -notmatch 'TypeMismatch' -or $diagnostic -notmatch 'success') {
        throw "Expected refusal of changed output. $diagnostic"
    }
    Write-Host 'Rejected modified output byte'
} finally {
    $PSNativeCommandUseErrorActionPreference = $true
    [IO.File]::WriteAllText($path, $original)
}

if ($Native) {
    if ((Get-FileHash -LiteralPath $exe).Hash -cne $digest) { throw 'Image changed' }
    $process = [Diagnostics.Process]::new()
    $process.StartInfo.FileName = $exe
    $process.StartInfo.UseShellExecute = $false
    $process.StartInfo.RedirectStandardOutput = $true
    $stdout = [IO.MemoryStream]::new()
    try {
        if (!$process.Start()) { throw 'Could not launch ARM64 sample' }
        $copy = $process.StandardOutput.BaseStream.CopyToAsync($stdout)
        if (!$process.WaitForExit(30000)) {
            $process.Kill()
            throw 'ARM64 output timeout'
        }
        $copy.GetAwaiter().GetResult()
        if ($process.ExitCode -ne 42 -or
            ![Linq.Enumerable]::SequenceEqual[byte]($stdout.ToArray(), [byte[]](52, 50, 10))) {
            throw "Unexpected exit $($process.ExitCode) or output bytes $($stdout.ToArray())"
        }
        Write-Host 'Native ARM64 exit 42, stdout 34 32 0A'
    } finally {
        $stdout.Dispose()
        $process.Dispose()
    }
}

# The expected checker refusal leaves LASTEXITCODE set in the Actions shell.
exit 0
