# Copyright 2026 TOS Network
#requires -Version 7.4

function Resolve-ArmDriver([string]$Path, [string]$ExpectedHash) {
    if ($ExpectedHash -cnotmatch '\A[0-9A-F]{64}\z') { throw 'Missing or malformed driver digest' }
    $image = Get-Item -LiteralPath $Path -ErrorAction Stop
    if ($image -isnot [IO.FileInfo] -or !$image.Length -or
        ($image.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Expected a regular driver file'
    }
    if ((Get-FileHash -LiteralPath $image.FullName -Algorithm SHA256).Hash -cne $ExpectedHash) {
        throw 'Driver digest mismatch'
    }
    return $image.FullName
}
