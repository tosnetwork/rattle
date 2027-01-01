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
then compiles and runs the scalar example with LLVM. Expect exit 42.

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

### Bootstrap the Windows ARM64 backend

Select the manual `backend` input or add `-Backend` to the linked driver
command. This experimental path also runs the driver and library probes.
Use a fresh export for each run.

The driver compiles two versions of the 38-crate backend graph. The
executable uses the Windows library from the previous step. The other
version uses the original os and std implementations for the limited
system calls handled by Rattle's own MIR interpreter. Both manifests
are built by the Windows driver. No Linux process, WSL installation or
cross-built binary is an input. The copied compiler crates get explicit
ARM64 targets in this export only. Proof-only crates have empty unit
lists. The other 35 files must contain complete units.

Following the [first backend bootstrap](https://github.com/anthropics/rattle/blob/8d3ca7598/rattle/windows-arm64/native/First.ps1),
the driver interprets the backend as a filter. It reads a crate name
and the Windows units, then writes the first native backend. That image
must build a second image from the same Windows units, and the second
must build a third. All three ARM64 PE images must match byte for byte and have identical
SHA256 digests. The third must turn the eight library probe files into a native
Vec executable that returns 42.

The interpreter can take hours. A failure or timeout leaves this step
unverified. Equality here checks backend reproduction with fixed MIR.
Driver self-compilation, clean build reproducibility and a theorem for
the generated machine code remain separate requirements.

### Rebuild the ARM64 compiler driver and backend together

Select the manual `self_build` input or use `-Link -Backend -SelfBuild`
with `arm_driver.ps1`. This includes all preceding probes. The driver
manifest follows the [self-build dependency list](https://github.com/anthropics/rattle/blob/8d3ca7598/rattle/windows-arm64/SelfBuild.ps1).
The compiler and library sources live under stable paths in the export
because serialized units can include source names.

The LLVM-built driver and the bootstrapped backend build generation two.
Generation two then compiles and links both tools again. All 42 driver
MIR files, 38 backend MIR files and both executables must match byte for
byte and by SHA256. The comparison prints sorted hashes with paths relative
to each generation. A failure reports the first differing byte offset,
starting at zero. To repeat the comparison from the repository root on
the same Windows machine, use the existing export directories.

```powershell
$root = 'C:/driver/rattle/windows-arm64/build/self-probe'
python -B tools/windows/arm_compare.py --generations "$root/generation-2" "$root/generation-3"
```

Generation three must compile, link and run the Vec probe with exit 42.
A successful run covers the two bootstrap tools. Reproducing the full
user command, cross-machine packaging, optimization and the Windows
executable theorem require further work.

### Build the Windows ARM64 user command

Select the manual `command` input, or add `-BuildCommand` to the
self-build switches. This uses the [command overlay](https://github.com/anthropics/rattle/tree/8d3ca7598/rattle/windows-arm64/native/command)
from the same prototype. The export pins the tree and adapts the
overlay to this fork's build diagnostics and file alias checks. The
Windows checks compare the volume and file index in open file metadata.

Both the command and the proof host embed a source identifier. The
overlay sorts normalized path and content hash records in ordinal order
before computing this identifier. Keep files from earlier previews
separate because the identifier can change with this correction. Run
`./tools/windows/test_arm_hash.ps1 -Root C:/driver` after the driver export
to test both identifiers with a deliberately reversed input order. The
driver and backend jobs compare these two identifiers before using
the transferred executable. They do not cover every build input.

The third bootstrap pair builds a 71-crate command. The command must
then rebuild itself twice with identical bytes and SHA256. The test copies the
last image and the seven library sources to `build/command-probe/Rattle ARM64`.
Run a build from another directory with the library next to the compiler.

```powershell
& 'C:/driver/rattle/windows-arm64/build/command-probe/Rattle ARM64/rattle.exe' build --unproved --crate-name probe --output probe.exe probe=main.rt,core,std
```

Use an explicit `#![targets("aarch64-windows")]` in main.rt. The probe
checks the Vec result, a hard link to the input as the output, and
versioned JSON for success and a Linux-only source refusal. The
experimental command defaults to Dev. Add `--baseline` to skip optional
call inlining and lower each specialized function through packed MIR.
Both modes share the ARM64 allocator, encoder and ABI. This differs from
the Linux x64 baseline generator. The native check requires three
distinct compiler images, byte-identical rebuilds by the Baseline and O3
images in their own modes, and exit 42 from every sample build.

### Experimental ARM64 O3

Use `-O3` with `build --unproved` for the per-crate MIR optimizer. The
command uses the large optimization budget, applies checked rewrites
before ARM64 specialization and reports how many function bodies the
optimizer emitted. The count includes the standard library. Explicit
`--notes` requests per-function diagnostics and is rejected. The command
keeps atomic operations and rejects `--whole-program`, `--no-fallback`
and `--profile`. It uses the ARM64 generator for optimized MIR. The x64
machine-code optimizer and its Linux executable proofs do not run here.

The unproved command omits the proof-only dependencies `inlined` and
`folded`. The size and layout contracts in
`compiler/backend/passes/optimize/src/terms/{fields,output}.rt` still
assume x86-64. Native reproduction alone cannot validate those contracts.
Corpus comparison, integrated executable proofs and clean-machine
distribution checks remain open.

### Program output and compiler diagnostics

The manual command run checks 70 programs and three compiler rejections
in Dev, Baseline and O3. The 219 checks cover all 26 first programs,
the 16 [ARM64 backend cases](https://github.com/anthropics/rattle/blob/8d3ca7598/rattle/windows-arm64/TestBackend.ps1#L155-L179),
and all 29 programs under library/integers, library/slots and
library/sorting. The two groups share slots/large_elements. The three
rejections are empty_match, main and syntax. To repeat it from the checkout on Windows
ARM64, use the command and its adjacent library from the same build.

```powershell
python -B tools/windows/arm_corpus.py 'C:/driver/rattle/windows-arm64/build/command-probe/Rattle ARM64/rattle.exe' rattle/tests
```

Each case gets a separate directory. The target annotation replaces a
blank line to preserve locations. The runner normalizes checkout line
endings to LF and compares process output as bytes. Six first programs must
panic with exit 132, the Linux message and the line and column in
main.rt. The strict addition in integers/methods and the six out-of-range
integers/mixed_signs programs must also exit 132 and report overflow
without a source location. The mixed_signs fitting case must match
fitting.stdout. All other programs must
exit zero with empty stderr. Twelve backend cases require empty stdout.
Missing output fixtures for other cases fail the check.
Compiler rejections require exit 1, exact stderr, empty stdout and no
executable. Every case runs even if a previous comparison failed.
These are unproved executions. Coverage excludes the other library
and language suites.

### Driver transfer between Windows jobs

With `backend`, `self_build` or `command` selected, the native reference build and backend bootstrap
have separate time limits. The first Windows ARM64 job checks the sample,
interpreter controls and standard library before uploading only the linked
driver. The artifact belongs to that run and attempt and expires after one
day. The job passes the expected SHA-256 separately to the dependent job.

The second Windows ARM64 job exports the pinned sources again, installs
the pinned native LLVM tools and checks the file digest and PE header
before running the driver. It repeats the driver controls and regenerates
the library and backend inputs. Neither the compiler cache nor a Linux
build host is needed. The transfer trusts the producing job. Matching a
digest establishes file identity, not compiler correctness.

The direct `arm_driver.ps1 -Link -Backend` route still works in one
invocation with a local checker. Run `test_arm_handoff.ps1` with
PowerShell 7.4 to check the file validation independently.

### Transfer the unproved ARM64 preview

With the manual command input, the build compares the three compiler
images again and packages the last image, seven adjacent libraries,
Vec example, notices and SHA256SUMS. It writes the ZIP twice with
fixed metadata and requires identical bytes. The artifact expires in
one day. This is a test artifact and has no independent signature.

Before creating the archive, the packager recomputes the two identifiers
from the prepared compiler and native source trees. Retargeting the
driver changes a compiler source file, so these values differ from
the identifiers checked on the fresh exports. The packager checks the
generated hash modules and requires the associated literal once in
the file-backed portion of the read-only `.rdata` section of the Dev,
Baseline and O3 commands, the Baseline and O3 rebuilds and the proof host.
This checks consistency of trusted build outputs. It does not establish
that the program uses the literal or authenticate the binary. Only the
Dev command ships in the preview.

A separate Windows ARM64 job checks out only the acceptance script.
It rejects the builder VM identity, checks the archive against the
builder digest, verifies the listed files and source revision, then
builds from a Unicode directory before and after moving the kit.
The consumer restricts PATH to System32. It compares original and
relocated PE images byte for byte in Dev, Baseline and O3. All six
runs must return 42. This tests relocation without developer tools
on PATH. It leaves network isolation and
operation on an unmanaged Windows installation open.

Use `accept-arm-preview.ps1 -Archive <zip> -Revision <commit> -Digest <hash>`
with PowerShell 7.4 on Windows ARM64. The optional `-VerifyOnly` skips
execution and permits a cross-host integrity check. Only use artifacts
from trusted builds. See [the bundled guide](ARM64-KIT.md).

### Check Linux contracts on a Windows ARM64 host

With the manual command input the native job also builds an experimental
proof host. After the command probe, from the repository root run the
following once per disposable export with the same Rust toolchain and
LLVM MinGW tools on PATH.

```powershell
python -B tools/windows/arm_proof.py C:/driver antt/target/release/antt.exe
```

The [community proof command](https://github.com/anthropics/rattle/tree/8d3ca7598/rattle/windows-arm64/native/prove)
supplies the source projection. The harness adapts it to the TOS
diagnostics and output preparation. It restores the x86-64 Linux
target in a private driver copy, while the compiler builds the tools
themselves for ARM64 Windows. The proof graph uses the original ABI
tables separately from the ARM64 backend's crate of the same name.

The command generates Rust shims from the same interfaces. Cargo
builds the adjacent AnTT DLL from the locked facade dependencies.
The harness compares the PE imports against DLL exports with
llvm-readobj, then checks Linux logic, contracts, a valid theorem,
proof holes, stale inputs, and a false claim. An explicit Windows
target must fail before replacing a previous output.

Trust the compiler, graph projection, native AnTT extensions, foreign
call adapters and DLL loader. Import names alone do not establish ABI
correctness. The checked program targets x86-64 Linux. This test does
not issue a Windows executable verdict or add proof tools to the
portable preview.
