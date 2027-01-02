# Copyright 2026 TOS Network
#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Checker,
    [Parameter(Mandatory)][string]$Executable
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$PSNativeCommandUseErrorActionPreference = $false
$model = (Resolve-Path -LiteralPath "$Root/arm64-model").Path
. "$model/arm64-run/Image.ps1"
$bytes = [IO.File]::ReadAllBytes($Executable)
$image = Read-Arm64Image $bytes
$proof = "$model/build/llvm-image"
New-Item -ItemType Directory "$proof/src" | Out-Null
$config = @{
    name = 'LlvmImage'
    mounts = @{ std = '../../../antt/lib'; native = '../../../antt/lib/native'; arm64 = '../../arm64'; win64 = '../../arm64-user' }
    'native-extensions' = @('nat')
} | ConvertTo-Json -Compress
[IO.File]::WriteAllText("$proof/antt-project.json", $config)
$claim = @"
from std.Bool use false, true
from std.Path use refl, ◌≡◌
from std.List use [], ◌∷◌
from arm64.Integer use put
from arm64.Machine use CPU, run
from win64 use Image, execute

abbrev image : Image
image = $image

abbrev initial : CPU → CPU
initial s = record s { pc = image.base; returned = false; fault = false }

pub entry_effect : (s : CPU) →
    run 2 image.base image.code (initial s) ≡
        record (initial s) { x = put s.x 0 42; pc = s.x 30; returned = true }
entry_effect s = refl

pub windows_return : execute 2 image 0 ≡
    (0, 18446744073709551600, 42, 1048576, 0, 18446744073709551600, 1)
windows_return = refl
"@
$path = "$proof/src/Lib.antt"
$claim = $claim.ReplaceLineEndings("`n") + "`n"
[IO.File]::WriteAllText($path, $claim)
& $Checker check --no-cache -j 2 $path
if ($LASTEXITCODE) { throw 'Unexpected LLVM entry effect' }
Write-Host 'Checked the LLVM entry effect and modeled Windows return'

# Replace the entry instruction in the extracted words with MOV W0,#43.
# Never write the mutation to the executable.
$bad = $claim -creplace '(code = \[ )[0-9]+,', ('${1}' + [string]0x52800560 + ',')
if ($bad -ceq $claim) { throw 'Missing LLVM entry mutation' }
try {
    [IO.File]::WriteAllText($path, $bad)
    $diagnostic = & $Checker check --no-cache -j 2 $path 2>&1 | Out-String
    if ($LASTEXITCODE -ne 1 -or $diagnostic -cnotmatch 'TypeMismatch: in .entry_effect.') {
        throw "Expected rejection of mutated LLVM entry. $diagnostic"
    }
} finally {
    [IO.File]::WriteAllText($path, $claim)
}
if (![Linq.Enumerable]::SequenceEqual($bytes, [IO.File]::ReadAllBytes($Executable))) {
    throw 'LLVM image changed during verification'
}
Write-Host 'Rejected a different LLVM return value'
exit 0
