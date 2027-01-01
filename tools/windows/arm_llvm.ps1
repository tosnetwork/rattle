# Copyright 2026 TOS Network
#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory, ParameterSetName='Compile')][string]$Checker,
    [Parameter(Mandatory, ParameterSetName='Tools')][switch]$ToolsOnly
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$PSNativeCommandUseErrorActionPreference = $true
if (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'Arm64') {
    throw 'Requires native ARM64 Windows'
}
$win = (Resolve-Path -LiteralPath "$Root/rattle/windows-arm64").Path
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
$reader = (Resolve-Path -LiteralPath "$bin/llvm-readobj.exe").Path
if ($env:GITHUB_PATH) { $bin >> $env:GITHUB_PATH }
if ($env:GITHUB_ENV) { "ARM_READER=$reader" >> $env:GITHUB_ENV }
if ($ToolsOnly) { return }
$checkerPath = (Resolve-Path -LiteralPath $Checker).Path
$tools = (New-Item -ItemType Directory -Path "$win/tools").FullName
rustc --edition 2024 -O "$win/stage0/llvm.rs" -o "$tools/mir-llvm.exe"
$result = & "$win/Stage0.ps1" "$win/examples/stage0.rt" -Backend LLVM -Run -Checker $checkerPath -Directory "$win/build/llvm-probe"
if (@($result).Count -ne 1 -or $result.Target -cne 'aarch64-windows' -or
    $result.Backend -cne 'LLVM' -or $result.NativeExit -ne 42) {
    throw 'Expected ARM64 LLVM sample to exit with 42'
}
. "$PSScriptRoot/arm_image.ps1"
Assert-ArmExecutable $result.Executable
Write-Host "LLVM sample exit 42, SHA256 $((Get-FileHash -LiteralPath $result.Executable).Hash)"
