# Copyright 2026 TOS Network
#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Archive,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{64}$')][string]$Digest,
    [Parameter(Mandatory)][ValidatePattern('^[a-f0-9]{40}$')][string]$Revision,
    [switch]$VerifyOnly
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
if (!$VerifyOnly -and (!$IsWindows -or
    [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'Arm64' -or
    [Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture -ne 'Arm64')) {
    throw 'Requires native Windows ARM64 PowerShell'
}
$folder = [IO.Directory]::CreateTempSubdirectory("rattle-arm-").FullName
$oldPath = $env:PATH
try {
    $stream = [IO.File]::OpenRead((Resolve-Path -LiteralPath $Archive).Path)
    try {
        if ((Get-FileHash -InputStream $stream -Algorithm SHA256).Hash -ine $Digest) {
            throw 'Archive hash mismatch'
        }
        $stream.Position = 0
        [IO.Compression.ZipFile]::ExtractToDirectory($stream, $folder)
    } finally { $stream.Dispose() }
    $kit = "$folder/rattle-arm64-windows"
    $records = [IO.File]::ReadAllLines("$kit/SHA256SUMS")
    foreach ($line in $records) {
        if ($line -cnotmatch '^([0-9a-f]{64})  (.+)$') { throw 'Malformed manifest' }
        $expected = $Matches[1]
        $name = $Matches[2]
        if ((Get-FileHash -LiteralPath "$kit/$name").Hash -ine $expected) { throw "Changed $name" }
    }
    $compiler = (Get-FileHash -LiteralPath "$kit/rattle.exe").Hash.ToLowerInvariant()
    $version = "experimental aarch64-windows unproved`nsource $Revision`ncompiler $compiler`n"
    if ([IO.File]::ReadAllText("$kit/VERSION") -cne $version) { throw 'Wrong package identity' }
    if ($VerifyOnly) { Write-Host "Verified ARM64 preview $Revision"; return }
    $client = (New-Item -ItemType Directory -Path "$folder/client 文件").FullName
    Copy-Item -LiteralPath "$kit/example/main.rt" -Destination $client
    $env:PATH = "$env:SystemRoot\System32"
    Push-Location -LiteralPath $client
    try {
        $PSNativeCommandUseErrorActionPreference = $false
        $modes = [ordered]@{ dev = @(); baseline = @('--baseline'); O3 = @('-O3') }
        foreach ($location in 'original','relocated') {
            if ($location -eq 'relocated') {
                $moved = "$folder/移动 Rattle ARM64"
                [IO.Directory]::Move($kit, $moved)
                $kit = $moved
            }
            foreach ($mode in $modes.Keys) {
                $name = "$location-$mode"
                $flags = $modes[$mode]
                & "$kit/rattle.exe" build @flags --unproved --threads 4 --crate-name probe --output "$name.exe" probe=main.rt,core,std
                if ($LASTEXITCODE) { throw "Build failed in $kit" }
                $image = [IO.File]::ReadAllBytes("$client/$name.exe")
                $offset = [BitConverter]::ToInt32($image, 60)
                if ([BitConverter]::ToUInt16($image, $offset + 4) -ne 0xaa64) { throw 'Unexpected machine' }
                & "$client/$name.exe"
                if ($LASTEXITCODE -ne 42) { throw "Unexpected Vec result $LASTEXITCODE" }
                if ($location -eq 'relocated') {
                    $original = [IO.File]::ReadAllBytes("$client/original-$mode.exe")
                    if (![Linq.Enumerable]::SequenceEqual[byte]($original, $image)) {
                        throw "Relocation changed the $mode sample executable"
                    }
                    Write-Host "$mode relocation matched. Both programs returned 42."
                }
            }
        }
    } finally { Pop-Location }
} finally {
    $env:PATH = $oldPath
    [IO.Directory]::Delete($folder, $true)
}

# The Actions shell must not propagate the expected Vec exit code.
exit 0
