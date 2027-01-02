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
if (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'Arm64') {
    throw 'Requires native ARM64 Windows'
}
$win = (Resolve-Path -LiteralPath "$Root/rattle/windows-arm64").Path
$checkerPath = (Resolve-Path -LiteralPath $Checker).Path
$package = 'llvm-mingw-20261215-ucrt-aarch64'
$sha = '229e7ee3a76c1a8a1814691508bbd1671976262f7b63b9c260aeac3bad047bc6'
$dest = (New-Item -ItemType Directory -Path "$win/build/llvm-tools").FullName
$zip = "$dest/llvm.zip"
curl.exe -fsSL --retry 3 -o $zip "https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/$package.zip"
if ((Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash -ne $sha) {
    throw 'LLVM MinGW archive digest mismatch'
}
tar.exe -xf $zip -C $dest
$bin = (Resolve-Path -LiteralPath "$dest/$package/bin").Path
if (!(Test-Path -LiteralPath "$bin/clang.exe" -PathType Leaf)) { throw 'Missing clang' }
$env:PATH = "$bin;$env:PATH"
clang.exe --version
$tools = (New-Item -ItemType Directory -Path "$win/tools").FullName
rustc --edition 2024 -O "$win/stage0/llvm.rs" -o "$tools/mir-llvm.exe"
$result = & "$win/Stage0.ps1" "$win/examples/stage0.rt" -Backend LLVM -Optimization 2 -Checker $checkerPath -Directory "$win/build/llvm-probe"
if (@($result).Count -ne 1 -or $result.Target -cne 'aarch64-windows' -or
    $result.Backend -cne 'LLVM' -or $null -ne $result.NativeExit) {
    throw 'Expected an unexecuted ARM64 LLVM sample'
}
. "$PSScriptRoot/arm_image.ps1"
Assert-ArmExecutable $result.Executable
& "$PSScriptRoot/arm_llvm_image.ps1" -Root $Root -Checker $checkerPath -Executable $result.Executable
if ($LASTEXITCODE) { throw 'ARM64 LLVM image check failed' }
$start = [Diagnostics.ProcessStartInfo]::new($result.Executable)
$start.UseShellExecute = $false
$process = [Diagnostics.Process]::Start($start)
try {
    if (!$process.WaitForExit(30000)) {
        $process.Kill()
        throw 'LLVM sample timeout'
    }
    if ($process.ExitCode -ne 42) { throw "Unexpected LLVM exit $($process.ExitCode)" }
} finally {
    $process.Dispose()
}
Write-Host "LLVM sample exit 42, SHA256 $((Get-FileHash -LiteralPath $result.Executable).Hash)"
if ($env:GITHUB_PATH) { $bin >> $env:GITHUB_PATH }
