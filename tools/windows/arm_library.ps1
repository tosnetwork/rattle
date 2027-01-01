# Copyright 2026 TOS Network
#requires -Version 7.4
function New-ArmLibraryManifest([string]$Win) {
    $rattle = (Resolve-Path -LiteralPath "$Win/..").Path
    . "$Win/stage0/BootstrapGraph.ps1"
    . "$Win/stage0/BootstrapSources.ps1"
    . "$Win/native/Library.ps1"
    $folder = (New-Item -ItemType Directory -Path "$Win/build/library-probe").FullName
    $roots = New-WindowsLibrary "$folder/library"
    Update-CompilerText "$folder/library/std/net/dns/settings.rt" 'parse_with_interfaces or of_system.' 'parse_with_interfaces.'
    $graph = @(Get-BootstrapGraph 'library/std')
    if (($graph.Name -join ',') -cne 'core,os,access,global,alloc,heap,std') {
        throw 'Unexpected standard library graph'
    }
    $lines = foreach ($crate in $graph) {
        if ($roots.ContainsKey($crate.Label)) {
            $path = $roots[$crate.Label]
        } else {
            $copy = "$folder/library/$($crate.Name)"
            Copy-Item -LiteralPath (Split-Path "$rattle/$($crate.Root)") -Destination $copy -Recurse
            $path = "$copy/lib.rt"
        }
        # Only these reviewed library roots opt in. Leave the resolver and
        # the source checkout unchanged, including its Linux defaults.
        $text = [IO.File]::ReadAllText($path)
        if ($text.Contains('#![targets(')) { throw "Unexpected targets in $path" }
        [IO.File]::WriteAllText($path, '#![targets("aarch64-windows")]' + "`n" + $text)
        $relative = [IO.Path]::GetRelativePath($rattle, $path).Replace('\','/')
        $needs = @($crate.Dependencies | ForEach-Object { ($_ -split '/')[-1] })
        "$($crate.Name)|$relative|library|$($needs -join ',')"
    }
    $source = "$folder/use_std.rt"
    [IO.File]::WriteAllText($source, @'
#![targets("aarch64-windows")]
use std::vec::Vec;

fn main() -> u8 {
    let mut values = Vec::new();
    values.push(40u8);
    values.push(2u8);
    values[0] + values[1]
}
'@)
    $lines += 'use_std|windows-arm64/build/library-probe/use_std.rt|crate|core,std'
    [IO.File]::WriteAllText("$folder/manifest.txt", ($lines -join "`n") + "`n")
    return $folder
}

function Invoke-ArmLibrary([string]$Win, [string]$Driver) {
    $folder = New-ArmLibraryManifest $Win
    Push-Location -LiteralPath "$Win/.."
    try {
        & $Driver "$folder/manifest.txt" $folder
        if ($LASTEXITCODE) { throw "Library compilation failed ($LASTEXITCODE)" }
        foreach ($name in 'core','os','access','global','alloc','heap','std','use_std') {
            $length = Test-ArmUnitFrames ([IO.File]::ReadAllBytes("$folder/$name.mir"))
            Write-Host "ARM64 $name MIR $length bytes"
        }
    } finally {
        Pop-Location
    }
}
