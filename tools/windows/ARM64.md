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

## Generate the compiler driver's MIR

Use a fresh checkout prepared with the same two pinned commits and
ARM64 Rust toolchain as above. The driver experiment is opt-in via the
`driver` workflow input or the `windows/arm-driver` branch. It can take
hours. Run the following from the repository root with the same
PowerShell error settings. Use a disposable short path and allow room
for the stage and module caches. Do not reuse untrusted cache entries.

```powershell
python -B tools/windows/arm_stage.py C:/driver --driver
Push-Location antt
cargo build --locked --release -j 4 -p antt --bin antt
Pop-Location
./tools/windows/arm_driver.ps1 -Root C:/driver -Checker antt/target/release/antt.exe
```

The exporter applies the proposal's compiler changes only to the
temporary tree. This fork tracks both local and retained blocks in its
interpreter. The stage library lacks reverse map iteration, so the
adaptation scans each map up to the exclusive upper bound, keeping
the original choice between the two predecessors.

The reference front end does not accept the test attribute. For the
driver export only, the exporter checks the exact digest of the ten
trailing unit tests in interpreter/src/machine/memory.rt before omitting
them from the temporary copy. A change to that suffix stops the export.
The original interpreter source and its test suite remain intact.

The driver maps unreachable match arms back to their source spans in
reverse order until the item changes. Stage 0 has no reverse iterator for
mutable slices. The temporary driver iterates over the same indices in
descending order and takes one mutable tuple reference per iteration.
The exporter requires the expected loop header exactly once.

The fork also accepts separators just after an integer radix prefix.
Its expansion crate calls the character form of `trim_start_matches`.
The bootstrap text library implements that form by advancing over
complete characters. Before the driver build, the workflow compiles
a small example with repeated, absent and multibyte prefixes to MIR.
The probe uses `-Staged` to process core and std in separate checker
processes. This limits peak memory while preserving the full runtime
and collections used by the driver.
In MIR-only mode this checks method resolution. Link mode also runs
the resulting ARM64 executable and requires exit 42.

The reference front end processes the compiler crates and the
`rattle-build` driver using the proposal's bootstrap library and shims.
The workflow checks the target and list ending of the resulting MIR
and records the file size and SHA256. The native sample checks run
separately. This step stops before LLVM code generation, executing a
self-hosted compiler, or proving the driver.

## Link the LLVM sample and run the native driver

Select the `link` input or push to `windows/arm-llvm` for the complete
experiment. For a local run, follow the driver preparation above through
the release build. Replace the final command with these two commands in
the same PowerShell session.

```powershell
./tools/windows/arm_llvm.ps1 -Root C:/driver -Checker antt/target/release/antt.exe
./tools/windows/arm_driver.ps1 -Root C:/driver -Checker antt/target/release/antt.exe -Link
```

The first command downloads the ARM64 UCRT archive from
[LLVM MinGW 20261215](https://github.com/mstorsjo/llvm-mingw/releases/tag/20261215),
checks its pinned SHA256 before extraction and adds its tools to the
session PATH. It builds the proposal's MIR emitter with ARM64 MSVC Rust,
then builds the scalar example with LLVM at O2. Before launching the
linked PE, arm_llvm_image.ps1 applies the pinned ARM64 machine model to
the extracted code. LLVM folds this loop into a two-instruction return.
Starting at the entry without a prior fault or return, the checked
effect for arbitrary registers, memory and flags sets X0 to 42 and
returns to X30, preserving all other registers, flags and memory. A
second equality checks the Windows user model's entry and return.
Changing the first instruction to return 43 in the extracted copy
must fail. The original executable must then exit with 42 on Windows.

These checks trust PE extraction and apply to this optimized entry.
They do not verify the source transformation, unreachable memory
helpers or the compiler driver itself.

The second command switches the driver session to Arm64Windows in the
fresh export, without extending Linux-only declarations to Windows.
It checks the resolved interface before emitting units. A Linux-only
copy of the sample must fail with a target diagnostic and no MIR.
The command retains the MIR checks and uses the proposal's
24-part LLVM build at O1 with a 32 MiB stack reserve. The new driver
must compile the sample from a manifest and emit a nonempty sequence of
length-prefixed units. It must then decode its own MIR and interpret
the sample to 42. Changing the final comparison from 21 to 22 must
produce a silent return of zero. The bootstrap interpreter reports a
nonzero return as a diagnostic, so the first case also requires the
exact message and no output file. These checks exercise the interpreter
and leave native code generation from the driver's MIR open. The LLVM
path trusts the emitter, native toolchain and runtime. The direct
sample's model result does not cover these binaries. Self-compilation
and a final executable theorem remain outstanding.

## Strict byte expressions on the ARM64 host

After the LLVM sample above, run this once in a fresh export with the
same pinned ARM64 LLVM tools on PATH. The Windows stage 0 workflow runs
it when linking is enabled.

```powershell
./tools/windows/arm_expression.ps1 -Root C:/driver -Checker antt/target/release/antt.exe
```

The [pinned arithmetic driver](https://github.com/drussilla/rattle/blob/8d3ca7598c/rattle/windows-arm64/Build.ps1)
expands the sample into (2 + 4) × (10 − 3). AnTT checks that strict byte
operations in the Rattle language semantics agree with evaluation and
that executing the encoding returns 42 for arbitrary incoming W0 and W1.
The export copies the three language libraries to use the same physical
AnTT library as the instruction model.

The driver checks the packed encoding, entry point and all 64 linked
code bytes before native execution. The wrapper also flips one bit in
the certificate and requires rejection of the emitted_bytes claim. It
restores the proof and never executes modified code. The parser and
binding expansion remain trusted. The expression model does not cover
the LLVM compiler, arbitrary programs, system calls or concurrency.

## Linked branches, loops and calls on ARM64

After the LLVM tool setup, the link job also runs this command once in
the fresh driver export.

```powershell
./tools/windows/arm_control.ps1 -Root C:/driver -Checker antt/target/release/antt.exe
```

The [control-flow driver](https://github.com/drussilla/rattle/blob/8d3ca7598c/rattle/windows-arm64/Control.ps1)
uses the pinned Rust front end built on the ARM64 host. The count sample
adds 1 through 6 in a loop with a function call, takes the branch for
21 and returns 42. AnTT compares the first 280 linked program bytes
with the encoding and checks the result and one output event within
2048 steps for arbitrary incoming W0 and W1.

The model trusts the message adapter. Native execution checks the exit
and the exact output `Hello from ARM64 Windows!` followed by LF. The
wrapper checks the three imports and rejects both a changed encoding and
a different message event in the certificate. Only the original linked
program runs. The reference evaluator, parser and native system calls
remain outside the control-flow proof.

### Check the complete count image in the ARM64 user model

Run this after the control-flow sample and the initial arm_sample.ps1
setup in the same export.

```powershell
./tools/windows/arm_control_image.ps1 -Root C:/driver -Checker antt/target/release/antt.exe
```

The second check uses Drussilla's [Windows user model](https://github.com/drussilla/rattle/blob/8d3ca7598c/arm64-model/arm64-user/src/Lib.antt)
on the same count.exe. It follows the linked adapter and import thunks
from one modeled entry state within 4096 steps. A successful write returns
42 with the 26 expected bytes and restores SP, FP and LR. A failed write
and a one-byte-short write reach ExitProcess with status 256 and produce
zero and 25 bytes respectively. Changing the adapter's failure status to
257 in a copy of the extracted image must invalidate the failure proof.

Only normal output runs on Windows. PE extraction, import resolution and
the three synchronous API models remain trusted. This check is specific
to the count fixture and its frame layout. It does not establish a
general correspondence between the control-flow and machine models.

### Check both linked count branches against byte comparisons

```powershell
./tools/windows/arm_branches.ps1 -Root C:/driver -Checker antt/target/release/antt.exe
```

After the count build, apply the pinned [comparison theorems](https://github.com/drussilla/rattle/blob/8d3ca7598c/arm64-model/arm64-mir/src/Compare.antt)
to instruction pairs at byte offsets 36 and 196 from the entry.
The two source predicates are `result == 21` and `i <= n`. Under the
assumption that X1 and X0 hold the respective byte operands, B.NE
and B.HI take the opposite decisions and target offsets 80 and 264
when the comparison starts at the indicated address. The proof
checks the linked instruction words and rejects a claimed loop
exit one instruction early. The choice of sites and predicates is
manual. The proof does not derive the register inputs from the source.

### Compile the Windows standard library to MIR

The linked driver also checks the seven standard library crates and a
small program that pushes two bytes into a Vec. It writes eight framed
MIR files below `build/library-probe` in the disposable export. The
graph comes from the repository BUILD files. The pinned
[Windows library overlay](https://github.com/anthropics/rattle/tree/8d3ca7598/rattle/windows-arm64/native/library)
supplies os and std. The other five crates are copied from this checkout.
Only those seven copied roots get explicit Windows ARM64 targets.

The export checks the fork's DNS settings source digest before adapting
the overlay to remove the Linux resolver that reads interface names.
The explicit interface parser remains available. Host name lookup uses
the overlay's Windows implementation. The probe checks compilation and
MIR framing. Linking and running the Vec program requires the native
backend. Neither library behavior nor proof coverage follows from this
compilation step.
