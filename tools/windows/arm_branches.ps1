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
$model = "$Root/arm64-model"
. "$model/arm64-run/Image.ps1"
$image = Read-Arm64Image ([IO.File]::ReadAllBytes("$Root/rattle/windows-arm64/build/count/count.exe"))
$proof = "$model/build/count-branches"
New-Item -ItemType Directory "$proof/src" | Out-Null
$config = Get-Content -LiteralPath "$model/arm64-mir/antt-project.json" -Raw | ConvertFrom-Json -AsHashtable
$config.name = 'CountBranches'
foreach ($key in @($config.mounts.Keys)) {
    $config.mounts[$key] = '../' + $config.mounts[$key]
}
$config.mounts.arm64mir = '../../arm64-mir'
$config.mounts.win64 = '../../arm64-user'
[IO.File]::WriteAllText("$proof/antt-project.json", ($config | ConvertTo-Json -Compress))
$claim = @"
from Prim.Native.Nat use ℕ, ◌<◌
from std.Path use refl, ◌≡◌, ap, ◌∙◌
from std.Bool use not
from std.Option use some
from std.List use [], ◌∷◌
from native.List use get_or
from RattleLanguage.Operators use binary_value
from RattleLanguage.Value use bool
use RattleLanguage.Syntax as M
from arm64.Machine use CPU, step, transfer, relative
from arm64.Decode use decode
use arm64.Decode as D
from arm64mir.Arithmetic use byte
use arm64mir.Compare as C
from control use taken
from win64 use Image

abbrev image : Image
image = $image

abbrev word : ℕ → ℕ
word i = get_or image.code i 0
"@
foreach ($site in @(
    @{ label = 'result'; op = 'eq'; inverse = 'ne'; cc = 1; cmp = 9; target = 20 },
    @{ label = 'loop'; op = 'le'; inverse = 'gt'; cc = 8; cmp = 49; target = 66 }
)) {
    $name = $site.label
    $op = $site.op
    $inverse = $site.inverse
    $cc = $site.cc
    $cmp = $site.cmp
    $branch = $cmp + 1
    $delta = $site.target - $branch
    $claim += @"

pub ${name}_inverse : (x y : ℕ) → taken (C.cc C.$op) x y ≡ not (taken $cc x y)
${name}_inverse x y = grind_qf

pub ${name}_condition : (x y : ℕ) →
    binary_value M.$op (byte x) (byte y) ≡ some (bool (not (taken $cc x y)))
${name}_condition x y = C.decision C.$op x y ∙ ap (λ p. some (bool p)) (${name}_inverse x y)

pub ${name}_branch : decode (word $branch) ≡ D.branch $cc $delta
${name}_branch = refl

pub ${name}_jump : (s : CPU) → s.x 1 < 256 → s.x 0 < 256 →
    let t = step s (decode (word $cmp)) in
    step t (decode (word $branch)) ≡ transfer t (taken $cc (s.x 1) (s.x 0)) (relative t.pc $delta 524288 4)
${name}_jump s a b = C.transfer_correct C.$inverse s (word $branch) $delta a b ${name}_branch

"@
}
$path = "$proof/src/Lib.antt"
$claim = $claim.ReplaceLineEndings("`n") + "`n"
[IO.File]::WriteAllText($path, $claim)
& $Checker check --no-cache -j 2 $path
if ($LASTEXITCODE) { throw 'Linked conditional transfer proof failed' }
try {
    $wrong = $claim.Replace('D.branch 8 16', 'D.branch 8 15')
    [IO.File]::WriteAllText($path, $wrong)
    $diagnostic = & $Checker check --no-cache -j 2 $path 2>&1 | Out-String
    if ($LASTEXITCODE -ne 1 -or $diagnostic -cnotmatch 'TypeMismatch: in .loop_branch.') {
        throw "Expected rejection of displaced loop exit. $diagnostic"
    }
} finally {
    [IO.File]::WriteAllText($path, $claim)
}
Write-Host 'Checked linked result and loop conditions and rejected a displaced loop exit'
exit 0
