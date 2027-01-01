# Copyright 2026 TOS Network
# Run only on the disposable export from arm_stage.py.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Checker,
    [switch]$Native
)
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$PSNativeCommandUseErrorActionPreference = $true
$Root = (Resolve-Path $Root).Path
$Checker = (Resolve-Path $Checker).Path
if ($Native -and (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'Arm64')) {
    throw 'Native mode requires Windows ARM64'
}
. "$Root/rattle/windows-arm64/stage0/Emit.ps1"
. "$Root/arm64-model/arm64-run/Image.ps1"
$demo = "$Root/rattle/windows-arm64/build/demo"
$answer = & $Checker nf --no-cache -j 2 --whole --memory-limit 4GiB --step-limit 400000000000 "$demo/src/Lib.antt" result
if (@($answer).Count -ne 1 -or $answer -cnotmatch '^\("ok", (.+), "aarch64-windows", (.+)\)$') {
    throw 'Expected ARM64 Windows instruction selection and MIR'
}
$selection = $Matches[1]
$Matches[2] | Set-Content "$demo/sample.mir" -Encoding utf8NoBOM
ConvertTo-StageAssembly $selection | Set-Content "$demo/sample.s" -Encoding ascii
$exe = "$demo/sample.exe"
# The pinned Rust toolchain supplies the integrated assembler and linker.
$triple = 'aarch64-pc-windows-msvc'
$rustHost = rustc --print host-tuple
if ($Native -and $rustHost -cne $triple) { throw 'Native ARM64 Rust required' }
$linker = "$(rustc --print sysroot)/lib/rustlib/$rustHost/bin/rust-lld"
if ($IsWindows) { $linker += '.exe' }
@'
#![no_std]
core::arch::global_asm!(include_str!("sample.s"), options(raw));
'@ | Set-Content "$demo/emit.rs" -Encoding ascii
& rustc --edition 2024 --target $triple --crate-type lib --emit obj "$demo/emit.rs" -o "$demo/sample.obj"
& $linker -flavor link /machine:arm64 /entry:entry /subsystem:console /nodefaultlib /timestamp:0 "/out:$exe" "$demo/sample.obj"

$proof = "$Root/arm64-model/build/check"
New-Item -Force -ItemType Directory "$proof/src" | Out-Null
$config = @{
    name = 'Sample'
    mounts = @{ std = '../../../antt/lib'; native = '../../../antt/lib/native'; arm64 = '../../arm64'; win64 = '../../arm64-user' }
    'native-extensions' = @('nat')
} | ConvertTo-Json -Compress
[IO.File]::WriteAllText("$proof/antt-project.json", $config)
function Write-Claim([byte[]]$Bytes) {
    $image = Read-Arm64Image $Bytes
    $claim = @"
from std.Path use refl, ◌≡◌
from std.List use [], ◌∷◌
from win64 use Image, Report, execute

abbrev image : Image
image = $image

pub result : Report
result = execute 4096 image 0

pub exact : result ≡ (0, 18446744073709551600, 42, 1048576, 0, 18446744073709551600, 1)
unfolding result
exact = refl
"@
    [IO.File]::WriteAllText("$proof/src/Lib.antt", $claim.ReplaceLineEndings("`n") + "`n")
}
$bytes = [IO.File]::ReadAllBytes($exe)
$digest = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes))
Write-Claim $bytes
& $Checker check --no-cache -j 2 "$proof/src"
Write-Host "Modeled return 42 for $digest"

# Replace the first instruction with BRK #1 in memory only.
$pe = [BitConverter]::ToInt32($bytes, 60)
$sections = $pe + 264
if ([Text.Encoding]::ASCII.GetString($bytes, $sections, 5) -cne '.text') { throw 'Expected text first' }
$raw = [BitConverter]::ToInt32($bytes, $sections + 20)
[byte[]]$trap = 0x20, 0, 0x20, 0xd4
$trap.CopyTo($bytes, $raw)
Write-Claim $bytes
$PSNativeCommandUseErrorActionPreference = $false
$diagnostic = & $Checker check --no-cache -j 2 "$proof/src" 2>&1 | Out-String
if ($LASTEXITCODE -ne 1 -or $diagnostic -notmatch 'TypeMismatch' -or $diagnostic -notmatch 'exact') {
    throw "Expected refusal of modified code. $diagnostic"
}
Write-Host 'Rejected modified entry instruction'
Write-Claim ([IO.File]::ReadAllBytes($exe))
if ($Native) {
    if ((Get-FileHash $exe).Hash -cne $digest) { throw 'Image changed' }
    & $exe
    if ($LASTEXITCODE -ne 42) { throw "Unexpected native exit $LASTEXITCODE" }
    Write-Host 'Native ARM64 return 42'
}
exit 0
