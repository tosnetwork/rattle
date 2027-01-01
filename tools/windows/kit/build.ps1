# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
[CmdletBinding(DefaultParameterSetName='O3')]
param(
    [Parameter(Mandatory, Position=0)][string]$Source,
    [Parameter(Mandatory, Position=1)][string]$Output,
    [Parameter(ParameterSetName='O3')][switch]$Optimize,
    [Parameter(ParameterSetName='Baseline')][switch]$Baseline,
    [ValidateRange(1,8)][int]$Jobs = 4
)
$ErrorActionPreference = 'Stop'
$src = (Get-Item -LiteralPath $Source).FullName
$dest = $ExecutionContext.SessionState.Path.GetUnresolvedProviderPathFromPSPath($Output)
if (!$src.EndsWith('.rt') -or !$dest.EndsWith('.exe')) { throw 'Expected .rt input and .exe output' }
if (Test-Path -LiteralPath $dest) { throw 'Choose a new output path' }
if ($src.Contains(',') -or $PSScriptRoot.Contains(',')) { throw 'Commas in source and kit paths are unsupported' }
$rows = Get-Content -LiteralPath (Join-Path $PSScriptRoot 'libraries.txt') -Encoding UTF8
$names = foreach ($row in $rows) { $row.Split('=')[0] }
$words = @('build', '--unproved', '--target', 'x86_64-windows',
    '--threads', "$Jobs", '--crate-name', 'app', '--output', $dest,
    '--library-crates', ($names -join ','))
if ($Baseline) { $words += '--baseline' }
if ($Optimize) { $words += '-O3' }
# Embedded source locations must not include the kit installation directory.
# Keep external sources and the caller's output anchored to their original paths.
$prefix = $PSScriptRoot.TrimEnd([IO.Path]::DirectorySeparatorChar) + [IO.Path]::DirectorySeparatorChar
if ($src.StartsWith($prefix, [StringComparison]::Ordinal)) {
    $src = $src.Substring($prefix.Length).Replace('\\', '/')
}
$words += $rows
$words += "app=$src,core,std"
Push-Location -LiteralPath $PSScriptRoot
try {
    & (Join-Path $PSScriptRoot 'rattle.exe') @words
} finally {
    Pop-Location
}
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
if (!(Test-Path -LiteralPath $dest -PathType Leaf)) { throw 'Compiler returned no executable' }
