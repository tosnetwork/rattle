# Copyright 2026 TOS Network
#requires -Version 7.4
# Use the same relative source names for both generations. Source paths
# can appear in the serialized units.
function New-ArmDriverManifest([string]$Win) {
    $rattle = (Resolve-Path -LiteralPath "$Win/..").Path
    . "$Win/stage0/BootstrapSources.ps1"
    . "$Win/stage0/BootstrapGraph.ps1"
    $folder = (New-Item -ItemType Directory -Path "$Win/build/self-probe").FullName
    $entries = 'compiler/driver','compiler/driver/files','compiler/engine','compiler/encoding',
        'compiler/limits','compiler/backend/bodies:mir_library','compiler/pool','compiler/resolve',
        'compiler/interpreter','compiler/backend/codegen','compiler/base'
    $graph = [ordered]@{}
    $replace = Get-ReplacedDependencies
    foreach ($entry in $entries) {
        foreach ($crate in Get-BootstrapGraph $entry $replace) {
            $graph[$crate.Label] = $crate
        }
    }
    $expected = 'core,os,access,global,alloc,heap,std,std_lemmas,goal_lemmas,limits,base,encoding,stack,mir,memo,walk,pool,parallel,types,foreign,layout,object,codegen,mir_library,body,known,borrowck,files,syntax,traits,held,field_order,expansion,resolve,typeck,elaborate,engine,interpreter,lower,lang_items,driver'
    if (($graph.Values.Name -join ',') -cne $expected) { throw 'Unexpected driver dependencies' }
    $target = '#![targets("aarch64-windows")]'
    $lines = foreach ($crate in $graph.Values) {
        $name = $crate.Name
        $kind = 'crate'
        if ($crate.Label -clike 'library/*') {
            $kind = 'library'
            $path = "$Win/build/library-probe/library/$name/lib.rt"
        } elseif ($name -ceq 'codegen') {
            $path = "$Win/build/backend-probe/codegen/lib.rt"
        } else {
            $copy = "$folder/$name"
            Copy-Item -LiteralPath (Split-Path "$rattle/$($crate.Root)") -Destination $copy -Recurse
            $path = "$copy/lib.rt"
            if ($name -cin 'std_lemmas','goal_lemmas') {
                $text = [IO.File]::ReadAllText($path)
                if ($text.Contains('#![targets(')) { throw "Unexpected target in $name" }
                [IO.File]::WriteAllText($path, $target + "`n" + $text)
            } else {
                Update-CompilerText $path '#![targets("x86_64-linux")]' $target
            }
        }
        $relative = [IO.Path]::GetRelativePath($rattle, $path).Replace('\','/')
        $needs = @($crate.Dependencies | ForEach-Object { ($_ -split '[:/]')[-1] } | Select-Object -Unique)
        "$name|$relative|$kind|$($needs -join ',')"
    }
    Copy-Item -LiteralPath "$Win/stage0/bootstrap/rattle-build.rt" -Destination "$folder/main.rt"
    Update-CompilerText "$folder/main.rt" '#![targets("aarch64-windows", "x86_64-linux")]' $target
    $direct = @('core','std') + @($entries | ForEach-Object { ($_ -split '[:/]')[-1] })
    $lines += "rattle_build|windows-arm64/build/self-probe/main.rt|crate|$($direct -join ',')"
    [IO.File]::WriteAllText("$folder/manifest.txt", ($lines -join "`n") + "`n")
    return $folder
}

function New-ArmGeneration([string]$Root, [string]$Driver, [string]$Tool, [int]$Number) {
    $dest = (New-Item -ItemType Directory -Path "$Root/generation-$Number").FullName
    foreach ($program in 'rattle_build','rattle_arm64') {
        $manifest = if ($program -ceq 'rattle_build') { "$Root/manifest.txt" } else { "$Root/../backend-probe/windows.txt" }
        $out = (New-Item -ItemType Directory -Path "$dest/$program").FullName
        & $Driver $manifest $out | Out-Host
        if ($LASTEXITCODE) { throw "Generation $Number failed to compile $program" }
        $units = foreach ($line in [IO.File]::ReadAllLines($manifest)) {
            $name = $line.Split('|')[0]
            $path = "$out/$name.mir"
            $bytes = [IO.File]::ReadAllBytes($path)
            if ($name -cin 'std_lemmas','goal_lemmas','base_slices') {
                if ($bytes.Length) { throw "Unexpected code in $path" }
            } else {
                [void](Test-ArmUnitFrames $bytes)
            }
            $path
        }
        $count = if ($program -ceq 'rattle_build') { 42 } else { 38 }
        if ($units.Count -ne $count -or @(Get-ChildItem -LiteralPath $out -File).Count -ne $count) {
            throw "Unexpected unit set for $program"
        }
        $units = @($units | Sort-Object)
        $image = "$dest/$program.exe"
        & $Tool $program $image @units | Out-Host
        if ($LASTEXITCODE) { throw "Generation $Number failed to link $program" }
        Assert-ArmExecutable $image
    }
    return $dest
}

function Assert-ArmGenerations([string]$First, [string]$Second) {
    python -B "$PSScriptRoot/arm_compare.py" --generations $First $Second | Out-Host
    if ($LASTEXITCODE) { throw 'ARM64 generations differ or comparison failed' }
    $files = @(Get-ChildItem -LiteralPath $First -Recurse -File)
    if ($files.Count -ne 82 -or @(Get-ChildItem -LiteralPath $Second -Recurse -File).Count -ne 82) {
        throw 'Expected 80 MIR files and two executables per generation'
    }
    foreach ($file in $files) {
        $name = [IO.Path]::GetRelativePath($First, $file.FullName)
        $left = (Get-FileHash -LiteralPath $file.FullName -Algorithm SHA256).Hash
        $right = (Get-FileHash -LiteralPath "$Second/$name" -Algorithm SHA256).Hash
        if ($left -cne $right) { throw "Generations differ in $name" }
    }
}

function Invoke-ArmSelfBuild([string]$Win, [string]$Driver) {
    $root = New-ArmDriverManifest $Win
    Push-Location -LiteralPath "$Win/.."
    try {
        $second = New-ArmGeneration $root $Driver "$Win/build/backend-probe/backend-3.exe" 2
        $third = New-ArmGeneration $root "$second/rattle_build.exe" "$second/rattle_arm64.exe" 3
        Assert-ArmGenerations $second $third
        $sample = (New-Item -ItemType Directory -Path "$root/sample").FullName
        $manifest = "$Win/build/library-probe/manifest.txt"
        & "$third/rattle_build.exe" $manifest $sample
        if ($LASTEXITCODE) { throw 'Third generation failed to compile Vec' }
        $files = @([IO.File]::ReadAllLines($manifest) | ForEach-Object {
            "$sample/$($_.Split('|')[0]).mir"
        })
        $exe = "$sample/vec.exe"
        & "$third/rattle_arm64.exe" use_std $exe @files
        if ($LASTEXITCODE) { throw 'Third generation failed to link Vec' }
        Assert-ArmExecutable $exe
        $PSNativeCommandUseErrorActionPreference = $false
        & $exe
        if ($LASTEXITCODE -ne 42) { throw "Third generation Vec returned $LASTEXITCODE" }
        Write-Host 'ARM64 self-build matched 80 MIR files and both executables. Vec returned 42.'
    } finally {
        Pop-Location
    }
}
