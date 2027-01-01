# Copyright 2026 TOS Network
#requires -Version 7.4
param([Parameter(Mandatory)][string]$Root)

$ErrorActionPreference = 'Stop'
$native = "$Root/rattle/windows-arm64/native"
. "$native/Library.ps1"
$work = [IO.Directory]::CreateTempSubdirectory().FullName
try {
    # The compiler tree is always enumerated first. Its entry must sort
    # after the native script regardless of the filesystem's own order.
    $folder = (New-Item -ItemType Directory -Path "$work/windows-arm64/native/command" -Force).FullName
    $compiler = (New-Item -ItemType Directory -Path "$work/compiler").FullName
    $command = "$folder/Command.ps1"
    Copy-Item -LiteralPath "$native/command/Command.ps1" -Destination $command
    . $command
    $scriptHash = Get-TextHash ([IO.File]::ReadAllText($command).ReplaceLineEndings("`n"))
    foreach ($program in 'rattle','rattle-prove') {
        foreach ($value in 'first','changed') {
            [IO.File]::WriteAllText("$compiler/z.rt", "$value`r`n")
            $sourceHash = Get-TextHash "$value`n"
            $lines = @($program, "/command/Command.ps1 $scriptHash", "/z.rt $sourceHash")
            $expected = (Get-TextHash ($lines -join "`n")).Substring(0, 16).ToLowerInvariant()
            if (!(Get-HashSource $program).Contains('b"' + $expected + '"')) {
                throw "Unexpected ARM64 source hash for $program ($value)"
            }
        }
    }
} finally {
    Remove-Item -LiteralPath $work -Recurse -Force
}

. "$native/command/Command.ps1"
$ids = foreach ($program in 'rattle','rattle-prove') {
    $source = Get-HashSource $program
    if ($source -cnotmatch 'pub const HASH: &\[u8\] = b"([0-9a-f]{16})";') {
        throw "Missing ARM64 source identifier for $program"
    }
    $Matches[1]
}
$ids -join ','
