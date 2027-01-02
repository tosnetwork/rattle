# Copyright 2026 TOS Network
#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Checker
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$PSNativeCommandUseErrorActionPreference = $false
$Root = (Resolve-Path -LiteralPath $Root).Path
$exe = "$Root/rattle/windows-arm64/build/count/count.exe"
$model = "$Root/arm64-model"
. "$model/arm64-run/Image.ps1"
$bytes = [IO.File]::ReadAllBytes($exe)
$image = Read-Arm64Image $bytes
$proof = "$model/build/count-image"
New-Item -ItemType Directory "$proof/src" | Out-Null
Copy-Item "$model/build/check/antt-project.json" "$proof/antt-project.json"

# The output log starts with a single sentinel byte. The short write
# omits the trailing LF. The link register on failure points past BL.
$line = [Text.Encoding]::ASCII.GetBytes("Hello from ARM64 Windows!`n")
$log = [bigint]::new([byte[]](@(1) + $line), $true, $true)
$prefix = $log -shr 8
$claim = @"
from Prim.Native.Nat use ◌+◌
from std.Path use refl, ◌≡◌
from std.List use [], ◌∷◌
from win64 use Image, execute

abbrev image : Image
image = $image

pub success : execute 4096 image 0 ≡
    (0, 18446744073709551600, 42, 1048576, 0, 18446744073709551600, $log)
success = refl

pub failed : execute 4096 image 1 ≡
    (0, 18446744073709551368, 256, 1048464, 1048464, image.base + 384, 1)
failed = refl

pub short : execute 4096 image 2 ≡
    (0, 18446744073709551368, 256, 1048464, 1048464, image.base + 384, $prefix)
short = refl
"@
$path = "$proof/src/Lib.antt"
[IO.File]::WriteAllText($path, $claim.ReplaceLineEndings("`n") + "`n")
& $Checker check --no-cache -j 2 $path
if ($LASTEXITCODE) { throw 'Linked count image proof failed' }
Write-Host 'Checked count return, failed write and short write'

# Change MOV W0,#256 to MOV W0,#257 only in the extracted image.
# This is in the adapter, beyond the certified 280-byte program.
$word = [string]0x52802000
$changed = [string]0x52802020
$pattern = "(?<![0-9])$word(?![0-9])"
if ([regex]::Matches($image, $pattern).Count -ne 1) {
    throw 'Expected one adapter failure instruction'
}
$negative = "$model/build/count-mutated"
New-Item -ItemType Directory "$negative/src" | Out-Null
Copy-Item "$proof/antt-project.json" "$negative/antt-project.json"
$edited = $claim.Replace($image, ($image -replace $pattern, $changed))
$test = "$negative/src/Lib.antt"
[IO.File]::WriteAllText($test, $edited.ReplaceLineEndings("`n") + "`n")
$diagnostic = & $Checker check --no-cache -j 2 $test 2>&1 | Out-String
if ($LASTEXITCODE -ne 1 -or $diagnostic -cnotmatch 'TypeMismatch: in .failed.') {
    throw "Expected rejection of changed failure status. $diagnostic"
}
if (![Linq.Enumerable]::SequenceEqual($bytes, [IO.File]::ReadAllBytes($exe))) {
    throw 'Executable changed during image verification'
}
Write-Host 'Rejected a different failure status in the ARM64 output adapter'
exit 0
