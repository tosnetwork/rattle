# Copyright 2026 TOS Network
#requires -Version 7.4
function New-ArmCommandManifest([string]$Win) {
    $rattle = (Resolve-Path -LiteralPath "$Win/..").Path
    . "$Win/stage0/BootstrapSources.ps1"
    . "$Win/stage0/BootstrapGraph.ps1"
    . "$Win/native/Library.ps1"
    . "$Win/native/Backend.ps1"
    . "$Win/native/command/Command.ps1"
    $folder = (New-Item -ItemType Directory -Path "$Win/build/command-probe").FullName
    $command = New-WindowsCommand "$folder/source" "$Win/build/backend-probe/codegen"
    $backend = New-WindowsBackend "$folder/backend"
    $replace = Get-ReplacedDependencies
    foreach ($label in $backend.Dependencies.Keys) { $replace[$label] = $backend.Dependencies[$label] }
    $replace['compiler/backend/codegen'] += @('compiler/backend/link','compiler/backend/runtime')
    $entries = 'compiler/cli','compiler/driver','compiler/driver/files','compiler/engine','compiler/encoding',
        'compiler/limits','compiler/backend/link/versions:link_versions','compiler/backend/bodies:mir_library',
        'compiler/backend/codegen','compiler/backend/object','compiler/backend/runtime','compiler/pool',
        'compiler/pool/parallel','compiler/resolve','compiler/interpreter','compiler/mir','compiler/base','windows/program'
    # The executable theorem crates have no runtime definitions. Keep Linux
    # refinement outside this unproved command and retain every runtime dependency.
    $optimizer = 'compiler/backend/passes/optimize'
    $entries += @("$optimizer/apply","${optimizer}:mir_optimizer")
    foreach ($label in "$optimizer/apply","$optimizer/rewrite","${optimizer}:mir_optimizer") {
        $crateFolder = $label.Split(':')[0]
        $replace[$label] = @(foreach ($line in Get-Content -LiteralPath "$rattle/$crateFolder/BUILD.bazel") {
            if ($line -cmatch '^ *(?:deps = \[)?"//([^"]+)"' -and
                $Matches[1] -cnotin 'compiler/backend/passes/common/executable:inlined','compiler/backend/passes/statics/executable:folded') {
                if ($Matches[1] -ceq 'compiler/backend/codegen/baseline:x64_backend') { 'windows/x64_backend' } else { $Matches[1] }
            }
        })
    }
    $graph = [ordered]@{}
    foreach ($entry in @('library/std') + $entries) {
        foreach ($crate in Get-BootstrapGraph $entry $replace) {
            $graph[$crate.Label] = $crate
        }
    }
    $shared = @{}
    foreach ($list in 'backend-probe/windows.txt','self-probe/manifest.txt') {
        foreach ($line in [IO.File]::ReadAllLines("$Win/build/$list")) {
            $name, $path, $kind, $deps = $line.Split('|')
            $shared[$name] = $path
        }
    }
    $target = '#![targets("aarch64-windows")]'
    $lines = foreach ($crate in $graph.Values) {
        $name = $crate.Name
        $kind = if ($crate.Label -clike 'library/*') { 'library' } else { 'crate' }
        if ($command.Roots.ContainsKey($crate.Label)) {
            $path = $command.Roots[$crate.Label]
            if ($name -ceq 'compiler_source') {
                [IO.File]::WriteAllText($path, $target + "`n" + [IO.File]::ReadAllText($path))
            } elseif ($name -ceq 'cli') {
                Update-CompilerText $path '#![targets("x86_64-linux")]' $target
            }
        } elseif ($shared.ContainsKey($name)) {
            $path = "$rattle/$($shared[$name])"
        } else {
            if ($name -cnotin 'assembler','adapters','runtime','hosted','link','link_prune','link_versions','file_header','sparse_file',
                'hooks','profile','apply','rewrite','mir_optimizer') {
                throw "Unexpected command crate $name"
            }
            $copy = "$folder/$name"
            Copy-Item -LiteralPath (Split-Path "$rattle/$($crate.Root)") -Destination $copy -Recurse
            $path = "$copy/lib.rt"
            Update-CompilerText $path '#![targets("x86_64-linux")]' $target
        }
        $relative = [IO.Path]::GetRelativePath($rattle, $path).Replace('\','/')
        $needs = @($crate.Dependencies | ForEach-Object { ($_ -split '[:/]')[-1] } | Select-Object -Unique)
        "$name|$relative|$kind|$($needs -join ',')"
    }
    Update-CompilerText $command.Main '#![targets("x86_64-linux")]' $target
    $direct = @('core','std') + @($entries | ForEach-Object { ($_ -split '[:/]')[-1] })
    $lines += "rattle|windows-arm64/build/command-probe/source/rattle/rattle.rt|crate|$($direct -join ',')"
    if ($lines.Count -ne 71) { throw 'Unexpected command graph' }
    [IO.File]::WriteAllText("$folder/manifest.txt", ($lines -join "`n") + "`n")
    return $folder
}

function Copy-ArmCommandLibrary([string]$Folder, [string]$Rattle, [string[]]$Lines) {
    $library = (New-Item -ItemType Directory -Path "$Folder/library").FullName
    $list = foreach ($line in $Lines) {
        $name, $root, $kind, $deps = $line.Split('|')
        if ($kind -cne 'library') { continue }
        $from = Split-Path "$Rattle/$root"
        foreach ($file in Get-ChildItem -LiteralPath $from -File -Recurse) {
            if ($file.Extension -notin '.rt','.rs') { continue }
            $to = "$library/$name/$([IO.Path]::GetRelativePath($from, $file.FullName))"
            [void][IO.Directory]::CreateDirectory((Split-Path $to))
            [IO.File]::Copy($file.FullName, $to)
        }
        (@("$name=$name/lib.rt") + $deps | Where-Object { $_ }) -join ','
    }
    if ($list.Count -ne 7) { throw 'Expected seven library roots' }
    [IO.File]::WriteAllText("$library/crates.txt", ($list -join "`n") + "`n")
}

function Test-ArmCommand([string]$Command, [string]$Sample) {
    $source = 'main.rt'
    Copy-Item -LiteralPath $Sample -Destination $source
    $argsList = @('build','--unproved','--crate-name','probe','--threads','4','probe=main.rt,core,std')
    $report = & $Command @argsList --diagnostic-format json --output probe.exe
    if ($LASTEXITCODE -or ($report -join "`n") -cne '{"version":1,"error_count":0,"diagnostics":[]}') {
        throw "Expected successful JSON diagnostics, got $report"
    }
    Assert-ArmExecutable (Resolve-Path -LiteralPath probe.exe).Path
    $PSNativeCommandUseErrorActionPreference = $false
    & ./probe.exe
    if ($LASTEXITCODE -ne 42) { throw "Packaged command sample returned $LASTEXITCODE" }
    & $Command @argsList --baseline --output baseline.exe
    if ($LASTEXITCODE) { throw 'Baseline sample build failed' }
    Assert-ArmExecutable (Resolve-Path -LiteralPath baseline.exe).Path
    & ./baseline.exe
    if ($LASTEXITCODE -ne 42) { throw "Baseline sample returned $LASTEXITCODE" }
    $messages = & $Command @argsList -O3 --output optimized.exe 2>&1
    if ($LASTEXITCODE -or !($messages -cmatch 'ARM64 MIR optimizer emitted [1-9][0-9]* rewritten functions')) {
        throw "Expected optimized sample, got $messages"
    }
    Assert-ArmExecutable (Resolve-Path -LiteralPath optimized.exe).Path
    & ./optimized.exe
    if ($LASTEXITCODE -ne 42) { throw "Optimized sample returned $LASTEXITCODE" }
    $messages = & $Command @argsList -O3 --notes --output notes.exe 2>&1
    if ($LASTEXITCODE -ne 1 -or !($messages -cmatch 'does not support per-function --notes') -or
        (Test-Path -LiteralPath notes.exe)) {
        throw "Expected explicit --notes rejection, got $messages"
    }
    foreach ($extra in @('--whole-program'),@('--no-fallback'),@('--profile','missing.prof')) {
        $messages = & $Command @argsList -O3 @extra --output unsupported.exe 2>&1
        if ($LASTEXITCODE -ne 1 -or !($messages -cmatch 'only per-crate MIR optimization') -or
            (Test-Path -LiteralPath unsupported.exe)) {
            throw "Expected unsupported O3 option rejection for $extra, got $messages"
        }
    }
    $original = (Get-FileHash -LiteralPath $source).Hash
    [void](New-Item -ItemType HardLink -Path alias.exe -Target (Resolve-Path -LiteralPath $source).Path)
    $messages = & $Command @argsList --output alias.exe 2>&1
    if ($LASTEXITCODE -ne 1 -or !($messages -cmatch 'would overwrite an input') -or
        (Get-FileHash -LiteralPath alias.exe).Hash -cne $original -or
        (Get-FileHash -LiteralPath $source).Hash -cne $original) {
        throw "Expected input alias rejection, got $messages"
    }
    # The module is read through mod, so it has no explicit input identity.
    $module = Join-Path $PWD.Path 'helper.rt'
    [IO.File]::WriteAllText($module, 'pub fn answer() -> u8 { 42 }')
    $root = '#![targets("aarch64-windows")]' + "`nmod helper;`nfn main() -> u8 { helper::answer() }"
    [IO.File]::WriteAllText((Join-Path $PWD.Path 'entry.rt'), $root)
    $before = (Get-FileHash -LiteralPath $module).Hash
    foreach ($output in 'helper.RT','helper.Rt. ','implicit.Rs','proof.AnTT','library.RtI','library.RTc','library.RTO','library.Rtg','library.RtS','library.rTB') {
        $messages = & $Command build --unproved --threads 4 --crate-name entry --output $output entry=entry.rt,core,std 2>&1
        $expected = [regex]::Escape("writing $output would overwrite an input")
        if ($LASTEXITCODE -ne 1 -or !($messages -cmatch $expected) -or
            (Get-FileHash -LiteralPath $module).Hash -cne $before) {
            throw "Expected rejection of $output with intact module, got $messages"
        }
    }
    foreach ($output in 'helper.RS','helper.rS. ') {
        $file = Join-Path $PWD.Path $(if ($IsWindows) { 'helper.rs' } else { $output })
        [IO.File]::WriteAllText($file, 'fn helper() {}')
        $before = (Get-FileHash -LiteralPath $file).Hash
        $messages = & $Command shims helper.rt --crate-name probe --output $output 2>&1
        $expected = [regex]::Escape("writing $output would overwrite a source file")
        if ($LASTEXITCODE -ne 1 -or !($messages -cmatch $expected) -or
            (Get-FileHash -LiteralPath $file).Hash -cne $before) {
            throw "Expected source protection for $output, got $messages"
        }
    }
    foreach ($attempt in 1,2) {
        & $Command shims helper.rt --crate-name probe --output generated.RS
        if ($LASTEXITCODE -or !(Test-Path -LiteralPath generated.RS)) {
            throw "Could not write generated shims on attempt $attempt"
        }
    }
    $wrong = [IO.File]::ReadAllText($Sample).Replace('"aarch64-windows"', '"x86_64-linux"')
    [IO.File]::WriteAllText((Join-Path $PWD.Path 'wrong.rt'), $wrong)
    $json = & $Command build --unproved --threads 4 --crate-name wrong --output wrong.exe --diagnostic-format json wrong=wrong.rt,core,std 2> wrong.log
    if ($LASTEXITCODE -ne 1 -or (Test-Path -LiteralPath wrong.exe)) { throw 'Expected wrong target rejection' }
    $failure = ($json -join "`n") | ConvertFrom-Json
    if ($failure.version -ne 1 -or $failure.error_count -ne 1 -or
        $failure.diagnostics[0].kind -cne 'resolve' -or
        $failure.diagnostics[0].message -cnotmatch 'x86_64-linux') {
        throw "Expected Linux target diagnostic, got $json"
    }
}

function Invoke-ArmCommand([string]$Win) {
    $folder = New-ArmCommandManifest $Win
    $rattle = (Resolve-Path -LiteralPath "$Win/..").Path
    $tools = "$Win/build/self-probe/generation-3"
    $manifest = "$folder/manifest.txt"
    $lines = [IO.File]::ReadAllLines($manifest)
    $mir = (New-Item -ItemType Directory -Path "$folder/mir").FullName
    Push-Location -LiteralPath $rattle
    try {
        & "$tools/rattle_build.exe" $manifest $mir
        if ($LASTEXITCODE) { throw 'Command MIR build failed' }
        $units = @($lines | ForEach-Object { "$mir/$($_.Split('|')[0]).mir" })
        $exe = "$folder/first.exe"
        & "$tools/rattle_arm64.exe" rattle $exe @units
        if ($LASTEXITCODE) { throw 'Command link failed' }
        Assert-ArmExecutable $exe
        $hash = (Get-FileHash -LiteralPath $exe).Hash
        $library = @($lines | Where-Object { $_.Split('|')[2] -ceq 'library' } | ForEach-Object { $_.Split('|')[0] }) -join ','
        $words = foreach ($line in $lines) {
            $name, $root, $kind, $deps = $line.Split('|')
            (@("$name=$root") + $deps | Where-Object { $_ }) -join ','
        }
        foreach ($generation in 2,3) {
            $next = "$folder/command-$generation.exe"
            & $exe build --unproved --threads 4 --crate-name rattle --output $next --library-crates $library @words
            if ($LASTEXITCODE) { throw "Command generation $generation failed" }
            Assert-ArmExecutable $next
            python -B "$PSScriptRoot/arm_compare.py" $exe $next | Out-Host
            if ($LASTEXITCODE) { throw "ARM64 command generation $generation comparison failed" }
            if ((Get-FileHash -LiteralPath $next).Hash -cne $hash) { throw "Command generation $generation differs" }
            $exe = $next
        }
        # Each compiler must reproduce itself in the mode that built it.
        $seen = @($hash)
        foreach ($mode in '--baseline','-O3') {
            $stem = $mode.TrimStart('-')
            $first = "$folder/$stem.exe"
            $repeat = "$folder/$stem-repeat.exe"
            $options = @('build',$mode,'--unproved','--threads','4','--crate-name','rattle','--library-crates',$library)
            & $exe @options --output $first @words
            if ($LASTEXITCODE) { throw "$mode compiler build failed" }
            Assert-ArmExecutable $first
            $digest = (Get-FileHash -LiteralPath $first).Hash
            if ($seen -ccontains $digest) { throw "$mode compiler matches another mode" }
            $seen += $digest
            & $first @options --output $repeat @words
            if ($LASTEXITCODE) { throw "$mode compiler reproduction failed" }
            Assert-ArmExecutable $repeat
            python -B "$PSScriptRoot/arm_compare.py" $first $repeat | Out-Host
            if ($LASTEXITCODE) { throw "$mode compiler reproduction differs" }
            Write-Host "$mode compiler reproduced at SHA256 $digest"
        }
        $package = (New-Item -ItemType Directory -Path "$folder/Rattle ARM64").FullName
        Copy-ArmCommandLibrary $package $rattle $lines
        Copy-Item -LiteralPath $exe -Destination "$package/rattle.exe"
        $test = (New-Item -ItemType Directory -Path "$folder/consumer 文件").FullName
        Push-Location -LiteralPath $test
        try {
            Test-ArmCommand "$package/rattle.exe" "$Win/build/library-probe/use_std.rt"
        } finally {
            Pop-Location
        }
        python -B "$PSScriptRoot/arm_corpus.py" "$package/rattle.exe" "$rattle/tests"
        if ($LASTEXITCODE) { throw 'ARM64 program or rejection corpus failed' }
        Write-Host "Three Dev images match at SHA256 $hash. All three samples returned 42."
    } finally {
        Pop-Location
    }
}
