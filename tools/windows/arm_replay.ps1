# Copyright 2026 TOS Network
#requires -Version 7.4
function Test-ArmUnitFrames([byte[]]$Bytes) {
    $offset = 0
    while ($offset -lt $Bytes.Length) {
        if ($Bytes.Length - $offset -lt 8) { throw 'Truncated unit length' }
        $size = [BitConverter]::ToUInt64($Bytes, $offset)
        $offset += 8
        if (!$size -or $size -gt ($Bytes.Length - $offset)) { throw 'Invalid unit size' }
        $offset += [int]$size
    }
    if (!$offset) { throw 'Empty sample MIR' }
    return $offset
}

function Assert-ArmReplay([string]$Driver, [string]$Folder) {
    $inputFile = "$Folder/input.bin"
    [IO.File]::WriteAllBytes($inputFile, [byte[]]@())
    # The bootstrap interpreter writes stdout only for a zero return. It
    # reports every other outcome on stderr with exit status one.
    $PSNativeCommandUseErrorActionPreference = $false
    $output = "$Folder/sample.out"
    $messages = @(& $Driver --interpret sample $inputFile $output "$Folder/sample.mir" 2>&1)
    if ($LASTEXITCODE -ne 1 -or $messages.Count -ne 1 -or
        [string]$messages[0] -cne 'returned 42' -or (Test-Path -LiteralPath $output)) {
        throw "Expected interpreted sample to return 42, got $LASTEXITCODE $messages"
    }
    $output = "$Folder/control.out"
    $messages = @(& $Driver --interpret control $inputFile $output "$Folder/control.mir" 2>&1)
    if ($LASTEXITCODE -ne 0 -or $messages.Count -ne 0 -or
        !(Test-Path -LiteralPath $output -PathType Leaf) -or
        (Get-Item -LiteralPath $output).Length -ne 0) {
        throw "Expected silent zero return from control, got $LASTEXITCODE $messages"
    }
    Write-Host 'Driver interpreted sample and control MIR with returns 42 and 0'
}
