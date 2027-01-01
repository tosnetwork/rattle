# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
#requires -Version 5.1
[CmdletBinding(DefaultParameterSetName='Install')]
param(
    [Parameter(Mandatory)][string]$Archive,
    [Parameter(Mandatory)][ValidatePattern('^[a-fA-F0-9]{64}$')][string]$Sha256,
    [Parameter(Mandatory,ParameterSetName='Install')][string]$Destination,
    [Parameter(Mandatory,ParameterSetName='Verify')][switch]$VerifyOnly
)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
# Windows PowerShell may inherit a module search path from pwsh that
# omits Get-FileHash. Use the framework streaming API for all three checks.
function Get-PreviewDigest([IO.Stream]$Stream) {
    $algorithm = [Security.Cryptography.SHA256]::Create()
    try {
        return [BitConverter]::ToString($algorithm.ComputeHash($Stream)).Replace('-', '')
    } finally { $algorithm.Dispose() }
}
function Get-PreviewFileDigest([string]$Path) {
    $file = [IO.File]::OpenRead($Path)
    try { return Get-PreviewDigest $file } finally { $file.Dispose() }
}
$zip = (Get-Item -LiteralPath $Archive).FullName
if ($VerifyOnly) {
    $parent = [IO.Path]::GetTempPath()
} else {
    if ($env:OS -ne 'Windows_NT' -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64' -or $env:PROCESSOR_ARCHITEW6432) {
        throw 'Use native x64 Windows PowerShell'
    }
    $dest = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Destination)
    if ($dest.Contains(',') -or (Test-Path -LiteralPath $dest)) { throw 'Choose a new path without commas' }
    $parent = [IO.Path]::GetDirectoryName($dest)
    if (![IO.Directory]::Exists($parent)) { throw 'Missing parent directory' }
}
$stage = Join-Path $parent ("rt-" + [guid]::NewGuid().ToString('N'))
$kit = Join-Path $stage 'rattle-x64-windows'
$null = New-Item -ItemType Directory -Path $stage -ErrorAction Stop
try {
    $inputFile = [IO.File]::OpenRead($zip)
    try {
        if ((Get-PreviewDigest $inputFile) -ine $Sha256) { throw 'Incorrect archive digest' }
        $inputFile.Position = 0
        $package = [IO.Compression.ZipArchive]::new($inputFile, [IO.Compression.ZipArchiveMode]::Read)
        try {
            $names = [Collections.Generic.HashSet[string]]::new([StringComparer]::OrdinalIgnoreCase)
            foreach ($item in $package.Entries) {
                $name = $item.FullName
                if (!$name.StartsWith('rattle-x64-windows/', [StringComparison]::Ordinal) -or
                    $name -match '[\\:\x00-\x1f]|(^|/)(\.{1,2}|)(/|$)|[. ](/|$)' -or !$names.Add($name)) {
                    throw "Invalid archive path $name"
                }
            }
            [IO.Compression.ZipFileExtensions]::ExtractToDirectory($package, $stage)
        } finally { $package.Dispose() }
    } finally { $inputFile.Dispose() }
    $manifest = Join-Path $kit 'SHA256SUMS'
    $null = $names.Remove('rattle-x64-windows/SHA256SUMS')
    foreach ($line in [IO.File]::ReadAllLines($manifest)) {
        if ($line -cnotmatch '^([0-9a-f]{64})  (.+)$') { throw 'Invalid SHA256SUMS row' }
        $hash = $Matches[1]
        $relative = $Matches[2]
        if (!$names.Remove("rattle-x64-windows/$relative")) { throw "Unexpected manifest path $relative" }
        $path = Join-Path $kit $relative
        if ((Get-PreviewFileDigest $path) -ine $hash) { throw "File changed: $relative" }
    }
    if ($names.Count) { throw 'Unlisted files in preview archive' }
    $version = [IO.File]::ReadAllText((Join-Path $kit 'VERSION'))
    if ($version -cnotmatch '\Aexperimental x86_64-windows unproved\nsource ([0-9a-f]{40})\ncompiler ([0-9a-f]{64})\n\z') {
        throw 'Unexpected preview version'
    }
    $revision = $Matches[1]
    if ((Get-PreviewFileDigest (Join-Path $kit 'rattle.exe')) -ine $Matches[2]) { throw 'Compiler identity mismatch' }
    foreach ($required in 'build.ps1','example/src/main.rt','example/expected.txt','LICENSE','NOTICE','README.md','libraries.txt') {
        if (![IO.File]::Exists((Join-Path $kit $required))) { throw "Missing $required" }
    }
    $rows = [IO.File]::ReadAllLines((Join-Path $kit 'libraries.txt'))
    $expected = 'core','os','access','global','alloc','heap','std'
    if ($rows.Length -ne $expected.Length) { throw 'Unexpected library count' }
    for ($i = 0; $i -lt $rows.Length; $i++) {
        $key = $expected[$i]
        $entry = "library/$key/src/lib.rt"
        if ($rows[$i].Split(',')[0] -cne "$key=$entry" -or ![IO.File]::Exists((Join-Path $kit $entry))) {
            throw "Invalid library $key"
        }
    }
    if ($VerifyOnly) { Write-Output "Verified archive contents at $revision"; return }
    [IO.Directory]::Move($kit, $dest)
    Write-Output "Installed unproved x64 preview at $dest from $revision"
} finally {
    if ([IO.Directory]::Exists($stage)) { [IO.Directory]::Delete($stage, $true) }
}
