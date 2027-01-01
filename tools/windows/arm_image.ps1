# Copyright 2026 TOS Network
function Assert-ArmExecutable([string]$Path) {
    $header = llvm-readobj.exe --file-headers $Path
    if ($LASTEXITCODE -or !($header -cmatch '^\s*Machine: IMAGE_FILE_MACHINE_ARM64 \(0xAA64\)$') -or
        !($header -cmatch '^\s*Magic: 0x20B$') -or !($header -cmatch '^\s*AddressOfEntryPoint: 0x[1-9A-F][0-9A-F]*$')) {
        throw "Expected ARM64 PE32+ executable with an entry point at $Path"
    }
}
