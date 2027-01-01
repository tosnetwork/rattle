# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
#requires -Version 5.1
# Runs code from the supplied archive. Use only with a trusted build.
[CmdletBinding()]
param(
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256
)
$ErrorActionPreference = 'Stop'
$oldPath = $env:PATH
$root = Join-Path ([IO.Path]::GetTempPath()) ("rt-" + [guid]::NewGuid().ToString('N'))
$kit = Join-Path $root 'Rattle preview'
$work = Join-Path $root 'client'
$archive = Join-Path $PSScriptRoot 'rattle-x64-windows.zip'
$expected = '93da4fff4625ee940259447dc24ed4c5ef5bf9ce944c9c4425e1da35ace70844'

function Test-BankOutput([string]$File) {
    $process = [Diagnostics.Process]::new()
    $process.StartInfo.FileName = $File
    $process.StartInfo.WorkingDirectory = $work
    $process.StartInfo.UseShellExecute = $false
    $process.StartInfo.RedirectStandardOutput = $true
    $output = [IO.MemoryStream]::new()
    $sha = [Security.Cryptography.SHA256]::Create()
    try {
        if (!$process.Start()) { throw 'Could not launch bank' }
        $copy = $process.StandardOutput.BaseStream.CopyToAsync($output)
        if (!$process.WaitForExit(30000)) {
            $process.Kill()
            $process.WaitForExit()
            throw 'bank timed out'
        }
        $null = $copy.GetAwaiter().GetResult()
        $hash = [BitConverter]::ToString($sha.ComputeHash($output.ToArray())).Replace('-', '')
        if ($process.ExitCode -ne 0 -or $hash -ine $expected) {
            throw "Unexpected bank exit $($process.ExitCode) or stdout digest $hash"
        }
        Write-Host "$File exit 0 stdout SHA256 $hash"
    } finally {
        $sha.Dispose()
        $output.Dispose()
        $process.Dispose()
    }
}

New-Item -ItemType Directory -Path $root | Out-Null
try {
    $env:PATH = "$env:SystemRoot\System32"
    [Environment]::OSVersion.VersionString
    & "$PSScriptRoot\install-preview.ps1" -Archive $archive -Sha256 $Sha256 -Destination $kit
    Get-Content -LiteralPath "$kit\VERSION"
    New-Item -ItemType Directory -Path $work | Out-Null
    Copy-Item -LiteralPath "$kit\example\src\main.rt" -Destination "$work\main.rt"
    Push-Location -LiteralPath $work
    try {
        foreach ($mode in 'dev','baseline','optimized') {
            $options = @{}
            if ($mode -eq 'baseline') { $options.Baseline = $true }
            if ($mode -eq 'optimized') { $options.Optimize = $true }
            $file = Join-Path $work "$mode.exe"
            & "$kit\build.ps1" "$work\main.rt" $file @options
            if ($LASTEXITCODE -ne 0) { throw "Compilation failed in $mode" }
            Test-BankOutput $file
        }
    } finally { Pop-Location }
} finally {
    $env:PATH = $oldPath
    [IO.Directory]::Delete($root, $true)
}
