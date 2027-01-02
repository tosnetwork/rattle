# Copyright 2026 TOS Network
#requires -Version 7.4
[CmdletBinding()]
param(
    [Parameter(Mandatory)][string]$Root,
    [Parameter(Mandatory, ParameterSetName='Build')][string]$Checker,
    [Parameter(ParameterSetName='Build')][string]$DriverOutput,
    [Parameter(Mandatory, ParameterSetName='Resume')][string]$DriverInput,
    [Parameter(Mandatory, ParameterSetName='Resume')][string]$ExpectedHash,
    [switch]$Link,
    [switch]$Backend,
    [switch]$SelfBuild,
    [switch]$BuildCommand
)
$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest
$PSNativeCommandUseErrorActionPreference = $true
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
if (!$IsWindows -or [Runtime.InteropServices.RuntimeInformation]::OSArchitecture -ne 'Arm64') {
    throw 'Requires native ARM64 Windows'
}
if ($BuildCommand -and !$SelfBuild) { throw "BuildCommand requires -SelfBuild" }
if ($SelfBuild -and !$Backend) { throw "SelfBuild requires -Backend" }
if ($Backend -and !$Link) { throw "Backend requires -Link" }
$win = (Resolve-Path -LiteralPath "$Root/rattle/windows-arm64").Path
$resume = $PSCmdlet.ParameterSetName -eq 'Resume'
if (($resume -or $DriverOutput) -and !$Link) { throw 'Handoff requires -Link' }
if ($resume) {
    . "$PSScriptRoot/arm_handoff.ps1"
    $driver = Resolve-ArmDriver $DriverInput $ExpectedHash
} else {
    $checkerPath = (Resolve-Path -LiteralPath $Checker).Path
    # Exercise the same core text methods before spending hours staging the compiler.
    $probe = & "$win/Stage0.ps1" "$PSScriptRoot/arm_trim.rt" -Backend LLVM -Runtime -Collections -Staged `
        -Checker $checkerPath -MemoryGiB 8 -ArenaNodes 48000000 -MirOnly:(!$Link) -Run:$Link -Directory "$win/build/trim-probe"
    if (@($probe).Count -ne 1 -or $probe.Target -cne 'aarch64-windows' -or
        !(Test-Path -LiteralPath $probe.Mir -PathType Leaf)) {
        throw 'Expected an ARM64 Windows trim probe'
    }
    if ($Link) {
        . "$PSScriptRoot/arm_image.ps1"
        Assert-ArmExecutable $probe.Executable
        if ($probe.NativeExit -ne 42) { throw "Character trimming failed with $($probe.NativeExit)" }
    }
}
Push-Location -LiteralPath $win
try {
    if ($Link) {
        # The proposal switches the session platform later, in native/Compiler.ps1.
        # Do it before building the driver, in the disposable export only.
        . ./stage0/BootstrapSources.ps1
        Update-CompilerText "$win/../compiler/driver/src/outputs.rt" 'TARGET: BuildTarget = BuildTarget::X64Linux;' 'TARGET: BuildTarget = BuildTarget::Arm64Windows;'
        $source = "$win/stage0/bootstrap/rattle-build.rt"
        Update-CompilerText $source 'use resolve::Interface;' 'use resolve::{BuildTarget, Interface};'
        Update-CompilerText $source '    let layouts = match session.codegen_interface(pool) {' @'
    if !types.targets().contains(&BuildTarget::Arm64Windows) {
        return Err(String::from("source does not target Windows ARM64"));
    }
    let layouts = match session.codegen_interface(pool) {
'@.ReplaceLineEndings("`n")
    }
    if (!$resume) {
        $result = & ./stage0/TestCompilerCrate.ps1 driver -MirOnly:(!$Link) -Checker $checkerPath `
            -BatchesPerCheck 8 -StageCache ./build/compiler-cache -ModuleCache ./build/checker-cache
        if (@($result).Count -ne 1 -or $result.Target -cne 'aarch64-windows') {
            throw 'Expected a single ARM64 Windows driver result'
        }
        $mir = Get-Item -LiteralPath $result.Mir
        if ($mir.Name -cne 'rattle-build.mir') { throw 'Unexpected driver output' }
        $reader = [IO.File]::OpenText($mir.FullName)
        try {
            if ($reader.ReadLine() -cne '-- target aarch64-windows' -or $reader.Peek() -lt 0) {
                throw 'Expected ARM64 Windows MIR with a nonempty function list'
            }
        } finally {
            $reader.Dispose()
        }
        $suffix = [Text.Encoding]::UTF8.GetBytes(" ∷ []`n")
        $file = $mir.OpenRead()
        try {
            [void]$file.Seek(-$suffix.Length, [IO.SeekOrigin]::End)
            foreach ($byte in $suffix) {
                if ($file.ReadByte() -ne $byte) { throw 'Missing final MIR list element' }
            }
        } finally {
            $file.Dispose()
        }
        $digest = (Get-FileHash -LiteralPath $mir.FullName -Algorithm SHA256).Hash
        Write-Host "Driver MIR $($mir.Length) bytes SHA256 $digest"
        if ($Link) {
            if ($result.Backend -cne 'LLVM') { throw 'Expected LLVM driver' }
            $driver = (Resolve-Path -LiteralPath $result.Executable).Path
        }
    }
    if ($Link) {
        . "$PSScriptRoot/arm_image.ps1"
        Assert-ArmExecutable $driver
        $test = (New-Item -ItemType Directory -Path "$win/build/driver-probe").FullName
        $manifest = "$test/manifest.txt"
        Set-Content -LiteralPath $manifest -Encoding utf8NoBOM -Value 'sample|examples/stage0.rt|program|'
        & $driver $manifest $test
        . "$PSScriptRoot/arm_replay.ps1"
        $offset = Test-ArmUnitFrames ([IO.File]::ReadAllBytes("$test/sample.mir"))
        $example = [IO.File]::ReadAllText("$win/examples/stage0.rt")
        $control = $example.Replace('total == 21', 'total == 22')
        if ($control -ceq $example) { throw 'Missing sample condition' }
        [IO.File]::WriteAllText("$test/control.rt", $control)
        Set-Content -LiteralPath $manifest -Encoding utf8NoBOM -Value "control|$test/control.rt|program|"
        & $driver $manifest $test
        [void](Test-ArmUnitFrames ([IO.File]::ReadAllBytes("$test/control.mir")))
        Assert-ArmReplay $driver $test
        $other = "$test/linux.rt"
        $linux = $example.Replace('"aarch64-windows"', '"x86_64-linux"')
        [IO.File]::WriteAllText($other, $linux)
        Set-Content -LiteralPath $manifest -Encoding utf8NoBOM -Value "other|$other|program|"
        $PSNativeCommandUseErrorActionPreference = $false
        $diagnostics = & $driver $manifest $test 2>&1
        $status = $LASTEXITCODE
        $PSNativeCommandUseErrorActionPreference = $true
        if ($status -ne 1 -or !($diagnostics -cmatch '^source does not target Windows ARM64$') -or
            (Test-Path -LiteralPath "$test/other.mir")) {
            throw "Expected Linux-only sample rejection, got $status $diagnostics"
        }
        Write-Host "Native driver SHA256 $((Get-FileHash -LiteralPath $driver).Hash), sample MIR $offset bytes"
        $PSNativeCommandUseErrorActionPreference = $true
        . "$PSScriptRoot/arm_library.ps1"
        Invoke-ArmLibrary $win $driver
        if ($DriverOutput) {
            [IO.File]::Copy($driver, $DriverOutput, $false)
        }
        if ($Backend) {
            . "$PSScriptRoot/arm_backend.ps1"
            Invoke-ArmBackend $win $driver
            if ($SelfBuild) {
                . "$PSScriptRoot/arm_self.ps1"
                Invoke-ArmSelfBuild $win $driver
                if ($BuildCommand) {
                    . "$PSScriptRoot/arm_command.ps1"
                    Invoke-ArmCommand $win
                }
            }
        }
    }
} finally {
    Pop-Location
}

# The Actions shell inherits the expected refusal unless we return success.
exit 0
