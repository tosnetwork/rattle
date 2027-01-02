# Copyright 2026 TOS Network
#requires -Version 7.4
# Build the back end from the same checked graph twice. Only os and std
# differ between the interpreter's call model and the executable's host.
function New-ArmBackendManifests([string]$Win) {
    $rattle = (Resolve-Path -LiteralPath "$Win/..").Path
    . "$Win/stage0/BootstrapGraph.ps1"
    . "$Win/stage0/BootstrapSources.ps1"
    . "$Win/native/Library.ps1"
    . "$Win/native/Backend.ps1"
    $folder = (New-Item -ItemType Directory -Path "$Win/build/backend-probe").FullName
    $backend = New-WindowsBackend "$folder/backend"
    $replaced = Get-ReplacedDependencies
    foreach ($label in $backend.Dependencies.Keys) {
        $replaced[$label] = $backend.Dependencies[$label]
    }
    $codegen = New-WindowsCodegen "$folder/codegen"
    $backend.Roots['compiler/backend/codegen'] = "$codegen/lib.rt"
    $graph = [ordered]@{}
    foreach ($entry in 'windows/program','compiler/backend/codegen','compiler/encoding') {
        foreach ($crate in Get-BootstrapGraph $entry $replaced) {
            $graph[$crate.Label] = $crate
        }
    }
    $expected = 'core,os,access,global,alloc,heap,std,flat_ir,std_lemmas,goal_lemmas,limits,base,stack,encoding,mir,layout,pool,object,codegen,resume,static_loads,memo,walk,parallel,types,foreign,mir_library,fallback,base_slices,specializer,tables,x64_backend,mid,machine,flat,image,program'
    if (($graph.Values.Name -join ',') -cne $expected) { throw 'Unexpected backend graph' }
    $library = "$Win/build/library-probe/library"
    $lines = foreach ($crate in $graph.Values) {
        $name = $crate.Name
        $kind = 'crate'
        if ($crate.Label -clike 'library/*') {
            $kind = 'library'
            $path = "$library/$name/lib.rt"
        } else {
            if ($backend.Roots.ContainsKey($crate.Label)) {
                $path = $backend.Roots[$crate.Label]
            } else {
                $copy = "$folder/$name"
                Copy-Item -LiteralPath (Split-Path "$rattle/$($crate.Root)") -Destination $copy -Recurse
                $path = "$copy/lib.rt"
            }
            $text = [IO.File]::ReadAllText($path)
            $target = '#![targets("aarch64-windows")]'
            if ($name -cin 'std_lemmas','goal_lemmas','base_slices') {
                if ($text.Contains('#![targets(')) { throw "Unexpected target in $name" }
                [IO.File]::WriteAllText($path, $target + "`n" + $text)
            } elseif ($name -ceq 'codegen') {
                Update-CompilerText $path '#![targets("aarch64-windows", "x86_64-linux")]' $target
            } else {
                Update-CompilerText $path '#![targets("x86_64-linux")]' $target
            }
        }
        $relative = [IO.Path]::GetRelativePath($rattle, $path).Replace('\','/')
        $needs = @($crate.Dependencies | ForEach-Object { ($_ -split '[:/]')[-1] } | Select-Object -Unique)
        "$name|$relative|$kind|$($needs -join ',')"
    }
    Copy-Item -LiteralPath "$Win/native/rattle-arm64.rt" -Destination "$folder/main.rt"
    Update-CompilerText "$folder/main.rt" '#![targets("x86_64-linux")]' '#![targets("aarch64-windows")]'
    $lines += 'rattle_arm64|windows-arm64/build/backend-probe/main.rt|crate|core,std,program,codegen,encoding'
    $manifest = ($lines -join "`n") + "`n"
    [IO.File]::WriteAllText("$folder/windows.txt", $manifest)
    foreach ($name in 'os','std') {
        Copy-Item -LiteralPath "$rattle/library/$name/src" -Destination "$folder/model-$name" -Recurse
        $path = "$folder/model-$name/lib.rt"
        $text = [IO.File]::ReadAllText($path)
        if ($text.Contains('#![targets(')) { throw "Unexpected model target in $name" }
        [IO.File]::WriteAllText($path, '#![targets("aarch64-windows")]' + "`n" + $text)
        $old = "windows-arm64/build/library-probe/library/$name/lib.rt"
        if ($manifest.Split($old).Count -ne 2) { throw "Missing library root for $name" }
        $manifest = $manifest.Replace($old, "windows-arm64/build/backend-probe/model-$name/lib.rt")
    }
    [IO.File]::WriteAllText("$folder/model.txt", $manifest)
    return $folder
}

function New-ArmBackendUnits([string]$Folder, [string]$Driver, [string]$Profile) {
    $out = (New-Item -ItemType Directory -Path "$Folder/$Profile").FullName
    $manifest = "$Folder/$Profile.txt"
    & $Driver $manifest $out | Out-Host
    if ($LASTEXITCODE) { throw "Backend compilation failed for $Profile ($LASTEXITCODE)" }
    $files = foreach ($line in [IO.File]::ReadAllLines($manifest)) {
        $file = "$out/$($line.Split('|')[0]).mir"
        $bytes = [IO.File]::ReadAllBytes($file)
        # Proof-only crates contribute no executable units.
        if ($line.Split('|')[0] -cin 'std_lemmas','goal_lemmas','base_slices') {
            if ($bytes.Length) { throw "Unexpected executable units in $file" }
        } else {
            [void](Test-ArmUnitFrames $bytes)
        }
        $file
    }
    if ($files.Count -ne 38) { throw "Missing $Profile units" }
    return $files | Sort-Object
}

function Write-ArmBackendInput([string]$Path, [string[]]$Units) {
    $stream = [IO.File]::Open($Path, [IO.FileMode]::CreateNew)
    try {
        $stream.Write([Text.Encoding]::ASCII.GetBytes("rattle_arm64`n"))
        foreach ($file in $Units) { $stream.Write([IO.File]::ReadAllBytes($file)) }
    } finally {
        $stream.Dispose()
    }
}

function Invoke-ArmBackend([string]$Win, [string]$Driver) {
    $folder = New-ArmBackendManifests $Win
    Push-Location -LiteralPath "$Win/.."
    try {
        $model = @(New-ArmBackendUnits $folder $Driver model)
        $units = @(New-ArmBackendUnits $folder $Driver windows)
        $stream = "$folder/input.bin"
        Write-ArmBackendInput $stream $units
        $tool = "$folder/first.exe"
        & $Driver --interpret rattle_arm64 $stream $tool @model
        if ($LASTEXITCODE) { throw "Interpreting backend failed ($LASTEXITCODE)" }
        Assert-ArmExecutable $tool
        $previous = (Get-FileHash -LiteralPath $tool).Hash
        foreach ($generation in 2,3) {
            $next = "$folder/backend-$generation.exe"
            & $tool rattle_arm64 $next @units
            if ($LASTEXITCODE) { throw "Backend generation $generation failed ($LASTEXITCODE)" }
            Assert-ArmExecutable $next
            python -B "$PSScriptRoot/arm_compare.py" $tool $next | Out-Host
            if ($LASTEXITCODE) { throw "ARM64 backend generation $generation comparison failed" }
            $digest = (Get-FileHash -LiteralPath $next).Hash
            if ($digest -cne $previous) { throw "Backend generation $generation differs" }
            $tool = $next
        }
        Write-Host "Three ARM64 backend images agree at SHA256 $previous"
        $library = "$Win/build/library-probe"
        $files = @([IO.File]::ReadAllLines("$library/manifest.txt") | ForEach-Object {
            "$library/$($_.Split('|')[0]).mir"
        })
        $sample = "$folder/use_std.exe"
        & $tool use_std $sample @files
        if ($LASTEXITCODE) { throw "Vec program build failed ($LASTEXITCODE)" }
        Assert-ArmExecutable $sample
        $PSNativeCommandUseErrorActionPreference = $false
        & $sample
        if ($LASTEXITCODE -ne 42) { throw "Vec program returned $LASTEXITCODE" }
        Write-Host "ARM64 Vec program returned 42, SHA256 $((Get-FileHash -LiteralPath $sample).Hash)"
    } finally {
        Pop-Location
    }
}
