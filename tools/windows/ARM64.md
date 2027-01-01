# Experimental ARM64 Windows reference build

Copyright 2026 TOS Network

Run these commands on a disposable Windows ARM64 host with Git, Python,
PowerShell 7.4 or newer and the ARM64 MSVC Rust toolchain pinned in
`antt/rust-toolchain.toml`. The commands use the committed checkout and a
fresh export. Use a short output path. The experiment builds and runs
third-party code from [proposal 1659](https://github.com/anthropics/rattle/pull/1659).

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
git fetch --no-tags --depth=1 https://github.com/anthropics/rattle.git 3237c1496bb7566637d2bacf51c67d8c984d4e56 8d3ca7598c8f52c4f62c582980a54bc3986d15f9
python -B tools/windows/arm_stage.py C:/rt
cd antt
cargo build --locked -j 4 -p antt --bin antt
../tools/windows/arm_sample.ps1 -Root C:/rt -Checker target/debug/antt.exe -Native
```

For a cross-check, use the same nightly with the
`aarch64-pc-windows-msvc` Rust target installed and omit `-Native`.
The pinned reference front end evaluates one scalar program using a loop,
a call and unsigned arithmetic. The exporter redirects the stage's standard
library mount to the same physical copy used by the reference front end.
The assembly emitter, PE reader and ARM64 model come from the proposal.
Rust supplies the assembler and linker. No Linux tools are required on Windows.

AnTT checks an equality for the linked image under the imported single-threaded
model with 4096 steps. The expected result includes return value 42, restored
stack, frame and link registers, and empty output. Changing the first instruction
to a trap must fail that equality. Only the original image is eligible for
native execution. The script compares its digest again before launching it.

Trust the PE extraction, model, AnTT kernel and native arithmetic extension.
The reference evaluation additionally uses native character and string operations.
This experiment does not establish the source-to-MIR correspondence, the
correctness of the compiler or Windows loader, concurrency, or general ARM64
support. The model uses a preferred base and a synthetic initial CPU state.

## Linked output adapter

After the sample, use the same checker and exported tree.

```powershell
../tools/windows/arm_output.ps1 -Root C:/rt -Checker target/debug/antt.exe -Native
```

The second PE calls the same generated Rattle function, saves its result,
and calls the pinned proposal's `frontend/write.s` with a fixed message
of three bytes (`34 32 0a` in hex). The wrapper supplies the message.
The program's exit code comes from the function on a successful write.
The adapter calls GetStdHandle, WriteFile and ExitProcess through the
linked KERNEL32 import table.

AnTT checks the status, exit PC, exit code and output in the imported
single-thread model. A full write returns 42 with all three bytes. A
failed write exits 256 with no bytes. A short write exits 256 with the
first two bytes. Only the full write is tested against native Windows.
The model supplies synchronous API responses and resolved imports. These
claims do not cover arbitrary Windows handles or concurrent writes.

As a negative control the check changes only the last message byte from
LF to an exclamation mark in memory. AnTT must reject the original success
claim. The native check runs only the unchanged image after matching its
digest again.
