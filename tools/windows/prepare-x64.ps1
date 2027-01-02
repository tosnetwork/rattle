# Copyright 2026 TOS Network
#requires -Version 7.4
# Run in a clean Windows x64 runner checkout.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$package = 'llvm-mingw-20261215-ucrt-x86_64'
curl.exe -fsSL --retry 3 --max-time 600 -o llvm.zip "https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/$package.zip"
if ((Get-FileHash llvm.zip).Hash -ne '3a8a99a53ba23f48e8f9c41214e3170a97aeb1b0b7d9dd2eb4e2c514669a2797') { throw 'LLVM archive mismatch' }
tar.exe -xf llvm.zip -C D:/
$env:PATH = "D:/$package/bin;$env:PATH"
$env:STREAM_PAIR_CC = "x86_64-w64-mingw32-clang"
python -B -m unittest discover -s tools/windows -p test_build_runtime.py -v
python -B -m unittest discover -s tools/windows -p test_unwind.py -v
python -B tools/windows/prototype.py D:\rt
