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
if (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'Arm64') {
    throw 'Requires native ARM64 Windows'
}
$win = (Resolve-Path -LiteralPath "$Root/rattle/windows-arm64").Path
$checkerPath = (Resolve-Path -LiteralPath $Checker).Path
$dir = "$win/build/count"
$frontend = "$win/tools/frontend.exe"
if ((Test-Path -LiteralPath $dir) -or (Test-Path -LiteralPath $frontend)) {
    throw 'Expected a fresh control sample after the LLVM tool setup'
}
# Supply the packaged tool path so the proposal uses our pinned MSVC
# Rust compiler without fetching a second GNU toolchain.
rustc --edition 2024 "$win/frontend/main.rs" -o $frontend
if ($LASTEXITCODE) { throw 'Could not build the control front end' }
& "$win/Build.ps1" -Source "$win/examples/count.rt" -Checker $checkerPath -ControlFlow -Run
if ($LASTEXITCODE) { throw 'Control build failed' }

# Control.ps1 compares the child with the evaluator. Independently pin
# the expected exit and exact bytes so they cannot drift together.
$program = Get-Content -Raw -LiteralPath "$dir/program.json" | ConvertFrom-Json
$expected = [Text.Encoding]::UTF8.GetBytes("Hello from ARM64 Windows!`n")
if ($program.exit -ne 42 -or $program.words -ne 70 -or $program.messages -ne 2 -or
    $program.events.Count -ne 1 -or $program.events[0] -ne 1 -or
    ![Linq.Enumerable]::SequenceEqual($expected, [IO.File]::ReadAllBytes("$dir/expected.txt"))) {
    throw 'Unexpected reference result for the count fixture'
}
$imports = & llvm-readobj.exe --coff-imports "$dir/count.exe"
if ($LASTEXITCODE) { throw 'Could not read the count imports' }
foreach ($name in 'GetStdHandle','WriteFile','ExitProcess') {
    if (!($imports -cmatch "^\s*Symbol: $name ")) { throw "Missing $name import" }
}
$proof = "$dir/src/Lib.antt"
$source = [IO.File]::ReadAllText($proof)
if (!$source.Contains('≡ done 42 1') -or !($source -cmatch 'pub emitted_bytes : part0 ≡ ([0-9]+)')) {
    throw 'Expected a program encoding and a single output event'
}
$number = $Matches[1]
$changed = ([bigint]::Parse($number) -bxor [bigint]1).ToString()
$cases = @{
    emitted_bytes = $source.Replace("part0 ≡ $number", "part0 ≡ $changed")
    checked_result = $source.Replace('≡ done 42 1', '≡ done 42 2')
}
try {
    foreach ($claim in $cases.Keys) {
        [IO.File]::WriteAllText($proof, $cases[$claim])
        $diagnostic = & $checkerPath check --no-cache -j 1 $proof 2>&1 | Out-String
        if ($LASTEXITCODE -ne 1 -or $diagnostic -cnotmatch "TypeMismatch: in .${claim}." ) {
            throw "Expected rejection of $claim. $diagnostic"
        }
    }
} finally {
    [IO.File]::WriteAllText($proof, $source)
}
Write-Host 'Checked ARM64 control flow, exact native output, exit 42 and two negative claims'
exit 0
