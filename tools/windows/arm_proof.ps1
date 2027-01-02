# Copyright 2026 TOS Network
#requires -Version 7.4
param([Parameter(Mandatory)][string]$Win)
$ErrorActionPreference = 'Stop'
$rattle = (Resolve-Path -LiteralPath "$Win/..").Path
. "$Win/stage0/BootstrapSources.ps1"
. "$Win/stage0/BootstrapGraph.ps1"
. "$Win/native/Library.ps1"
. "$Win/native/command/Command.ps1"
. "$Win/native/prove/Prover.ps1"
$work = "$Win/build/proof-host"
$command = New-WindowsProver "$work/source" "$Win/build/backend-probe/codegen"
$crates = 'compiler/cli','compiler/driver','compiler/engine','compiler/encoding',
    'compiler/elaborate','compiler/limits','compiler/types','compiler/backend/link/versions:link_versions',
    'compiler/backend/bodies:mir_library','compiler/backend/codegen','compiler/backend/abi/ffi/adapters',
    'compiler/backend/abi/layout','compiler/backend/object','compiler/backend/runtime','compiler/pool',
    'compiler/pool/parallel','compiler/resolve','compiler/mir','compiler/base','compiler/antt',
    'compiler/proving/known-logic:known_logic','compiler/proving/statements','compiler/proving/goals','compiler/proving/prover'
$replace = Get-ReplacedDependencies
$replace['compiler/backend/codegen'] += @('compiler/backend/link','compiler/backend/runtime')
$ordered = [ordered]@{}
foreach ($label in @('library/std') + $crates) {
    foreach ($it in Get-BootstrapGraph $label $replace) { $ordered[$it.Label] = $it }
}
$lines = foreach ($it in $ordered.Values) {
    $needs = @($it.Dependencies | ForEach-Object { ($_ -split '[:/]')[-1] } | Select-Object -Unique)
    "$($it.Name)|$($it.Root)|$($needs -join ',')"
}
$direct = @('core','std') + @($crates | ForEach-Object { ($_ -split '[:/]')[-1] })
$lines += "rattle_prove|windows-arm64/build/proof-host/source/rattle/rattle-prove.rt|$($direct -join ',')"
[IO.File]::WriteAllLines("$work/graph.txt", [string[]]$lines)
