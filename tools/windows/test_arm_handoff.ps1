# Copyright 2026 TOS Network
#requires -Version 7.4
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
. "$PSScriptRoot/arm_handoff.ps1"

function Assert-Refused([string]$Path, [string]$Hash, [string]$Message) {
    try { [void](Resolve-ArmDriver $Path $Hash) }
    catch {
        if ($_.Exception.Message -cne $Message) { throw }
        return
    }
    throw "Unexpected acceptance of $Path"
}

$folder = [IO.Directory]::CreateTempSubdirectory('driver transfer ')
try {
    $path = Join-Path $folder.FullName 'driver.exe'
    [IO.File]::WriteAllBytes($path, [byte[]](77,90,1))
    $hash = (Get-FileHash -LiteralPath $path).Hash
    if ((Resolve-ArmDriver $path $hash) -cne $path) { throw 'Driver path changed' }
    Assert-Refused $path '' 'Missing or malformed driver digest'
    Assert-Refused $path "$hash`n" 'Missing or malformed driver digest'
    Assert-Refused $folder.FullName $hash 'Expected a regular driver file'
    [IO.File]::WriteAllBytes($path, [byte[]](77,90,2))
    Assert-Refused $path $hash 'Driver digest mismatch'
    [IO.File]::WriteAllBytes($path, [byte[]](77,90))
    Assert-Refused $path $hash 'Driver digest mismatch'
    [IO.File]::WriteAllBytes($path, [byte[]]@())
    Assert-Refused $path $hash 'Expected a regular driver file'
    Write-Host 'ARM64 driver handoff checks passed'
} finally {
    $folder.Delete($true)
}
