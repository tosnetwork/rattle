# Copyright 2026 TOS Network
#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory)][string]$Checker
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'Arm64') {
    throw 'Requires native ARM64 Windows'
}
$win = (Resolve-Path -LiteralPath "$Root/rattle/windows-arm64").Path
$checkerPath = (Resolve-Path -LiteralPath $Checker).Path
$dir = "$win/build/answer"
if (Test-Path -LiteralPath $dir) { throw 'Expected a fresh export for the arithmetic sample' }
# The pinned driver checks MIR, instruction execution, the packed encoding
# and the linked entry section before running the original image.
& "$win/Build.ps1" -Source "$win/examples/answer.rt" -Checker $checkerPath -Run
if ($LASTEXITCODE -ne 42) { throw "Expected native exit 42, got $LASTEXITCODE" }
$proof = "$dir/src/Lib.antt"
$source = [IO.File]::ReadAllText($proof)
if (!$source.Contains('mir_value = correct source 0 source_valid') -or
    !$source.Contains('checked_return a b = refl') -or
    !($source -cmatch 'pub emitted_bytes : machine_code ≡ ([0-9]+)')) {
    throw 'Expected the complete arithmetic certificate'
}
$number = $Matches[1]
$changed = ([bigint]::Parse($number) -bxor [bigint]1).ToString()
try {
    [IO.File]::WriteAllText($proof, $source.Replace("machine_code ≡ $number", "machine_code ≡ $changed"))
    $diagnostic = & $checkerPath check --no-cache -j 1 $proof 2>&1 | Out-String
    if ($LASTEXITCODE -ne 1 -or $diagnostic -notmatch 'TypeMismatch' -or $diagnostic -notmatch 'emitted_bytes') {
        throw "Expected rejection of changed machine code. $diagnostic"
    }
} finally {
    [IO.File]::WriteAllText($proof, $source)
}
Write-Host "ARM64 arithmetic returned 42 and rejected a changed encoding. SHA256 $((Get-FileHash -LiteralPath "$dir/answer.exe").Hash)"
exit 0
