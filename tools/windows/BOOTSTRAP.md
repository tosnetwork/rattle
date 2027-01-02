# Experimental Windows x64 bootstrap

Copyright 2026 TOS Network

Use an isolated Windows x64 test machine with no credentials, Git for Windows,
64-bit Python 3.11 or later, PowerShell 7.3 or later, rustup and the MSVC build tools.
This branch tests a compiler that cannot issue a proof verdict. Keep its
outputs separate from releases and verified Linux builds.

## Check direct imports against the Windows SDK

The [link workflow](../../.github/workflows/windows-links.yml) adapts
[OpenRattle's SDK checks](https://github.com/openrattleorg/rattle/blob/5d5a6c028b/rattle/library/std/windows-sdk/check.py)
to the Windows x64 runtime. From `tools/windows` on a Windows x64 host
with the Windows SDK, run these commands in an x64 Visual Studio Developer PowerShell.

```powershell
python -B -m unittest -v test_sdk
python -B check_sdk.py "$env:TEMP/sdk.inc"
cl /nologo /std:c++17 /EHsc /W4 /WX /I "$env:TEMP" runtime/test_sdk.cpp "/Fo$env:TEMP/sdk.obj" "/Fe$env:TEMP/sdk.exe"
& "$env:TEMP/sdk.exe"
```

The check resolves all 60 direct imports from system DLLs. For 42 C
call signatures it checks argument count, scalar width and signedness,
pointer category and non-void pointee size. Enum parameters use their
width. LARGE_INTEGER by value uses the signed 64-bit calling convention.
Assembly-only imports get export checks. Dynamically resolved functions,
struct field offsets, pointer contents and API behavior are outside this check.

## Reproduce the experiment

Start in a fresh checkout of the experiment commit. The
[Windows workflow](../../.github/workflows/windows-bootstrap.yml) has the
exact inputs and commands. Keep paths short. These commands stop at the
first failing native command in PowerShell 7.3 and later.

```powershell
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$package = 'llvm-mingw-20261215-ucrt-x86_64'
curl.exe -fsSL --retry 3 -o llvm.zip "https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/$package.zip"
if ((Get-FileHash llvm.zip).Hash -ne '3a8a99a53ba23f48e8f9c41214e3170a97aeb1b0b7d9dd2eb4e2c514669a2797') { throw 'LLVM archive mismatch' }
tar.exe -xf llvm.zip
$env:PATH = "$PWD/$package/bin;$env:PATH"
python -B tools/windows/prototype.py C:\rt
Push-Location C:\rt\antt
cargo build --locked -j 4 -p antt --bin antt
Pop-Location
```

The script needs only the current commit, including in a shallow clone.
It reads new files from `tools/windows/port` and edits to shared sources
from `tools/windows/port.patch`. These come from the compiler and library parts of
[proposal 1704](https://github.com/anthropics/rattle/pull/1704)
at `5cb489f86809b923fb2d2fa3ad480b9d547190c9`, with local notice and
driver changes. The Windows driver uses bootstrap.py instead of the Linux
make.sh. The exporter builds the two runtime routines from the assembly
and C sources in `tools/windows/runtime` using LLVM MinGW 20261215.
It derives import slots from `object/src/windows.rt`, checks the object
relocations, the linked dispatch section and both byte digests, then
writes `blobs.rt` and `unwind.rt` inside the export. Code and relative
frame records come from the same link. The pinned table includes the
ranges of 45 C functions and two assembly helpers. On stages 2 and 3 and all nine
bank images, the bootstrap also checks the full startup bytes at
entry + 7 and looks for exactly one copy of the dispatch routine in
the executable section. This does not prove which code paths reach it. Changes to either digest require
review of the generated code. The hash identifies bytes and does not
establish their correctness. The exporter uses a temporary Git
index and checks both resulting source tree hashes before extraction. It preserves the local
driver's failure reporting and output collision checks. It exports a clean
tree with symlink contents materialized. The checkout remains unchanged.

The seed is the external Qubitpage 0.3.0 x64 compiler. Its archive digest
came from the same publisher. Both pinned hashes identify the tested bytes.
They provide no independent evidence of source provenance. Only proceed if
you trust that executable and its descendants in the test environment.

```powershell
curl.exe -fsSL -o seed.zip https://qubitpage.com/downloads/rattle-windows/rattle-for-windows.zip
if ((Get-FileHash seed.zip).Hash -ne '8fa15a19fe473f6f234dd23e46c33d49f3a655a7ca14bab68d0efb5c4310cda7') { throw 'Archive mismatch' }
python -m zipfile -e seed.zip kit
$seed = 'kit/rattle-for-windows/rattle.exe'
if ((Get-FileHash $seed).Hash -ne '0543ee166f075e6d86b83c170cc39b531bdd58cfa0136192eedf43c7090c671c') { throw 'Seed mismatch' }
python -u C:\rt\tools\windows\bootstrap.py --antt C:\rt\antt\target\debug\antt.exe --seed $seed
```

Use a new output tree for each run. The script intentionally fails if
`rattle/build/windows-native` exists. It writes the argument files and
images there and prints each SHA-256. AnTT computes the ABI listings using
the project's enabled native extensions. The source identity covers the
selected Rattle modules and their dependency graph.

## Interpreting results

The seed builds a compiler in the default development mode (Dev). That compiler builds an optimized
compiler, which repeats the optimized build. Both optimized files must
match byte for byte. This test can detect a failure to reproduce, but a
shared seed defect can survive every stage.

Compiler builds use `--unchecked-targets` because much of the compiler
still declares Linux or lacks a target declaration. Every stage builds
the bank example in Dev, explicit `--baseline` and `-O3` modes with target checking enabled. Its
copy includes an explicit Windows target declaration. Each program must
exit successfully with the exact expected output.

Stage 3 also runs two [release cases from olekspa](https://github.com/olekspa/rattle-windows-compiler/blob/86829d4c5edf4d41204daf241c6f27cffdc5005c/port/bootstrap/check_release.py#L19-L33)
through the Windows build command with `-O3 --no-fallback`. The single
crate must return 42 and the call through a nested module in another
crate must return 73. Both must be silent and use the pinned runtime.
Switching each response file to Baseline must reject the flag and
preserve an existing output. The flag rejects whole-program retries.
Individual optimizations may still decline functions. These unproved
checks do not certify the executable or the seed.

The PE layout test checks the console layout, entry
point, permissions, import descriptors and address tables. For images with
the pinned runtime, the [OpenRattle ordered-import check](https://github.com/openrattleorg/rattle/blob/5d5a6c028b/rattle/tests/windows/check_mapped.py#L129-L141)
is adapted to compare the 60 runtime slots against the source inventory
used by WinUser. The check includes the gaps between DLLs and the final
null slot. Extra application DLLs may follow. Swapping ExitProcess and
VirtualAlloc in both the lookup and address tables must fail even though
the two copies still agree. The runtime initializes its own pointers. This layout has no base relocation directory.
The seed may emit four or five sections. Later stages and bank images
must include the read-only manifest, .pdata and .xdata sections. The
[unwind checks](mapping/README.md#experimental-x64-unwind-table) include
a Windows lookup test in three compilation modes. Complete stack walks
across the Rattle and Windows stack switch remain outside this check.
The manifest opts into long paths on hosts with LongPathsEnabled set.
The compiler never changes host policy. See [Microsoft’s path length requirements](https://learn.microsoft.com/en-us/windows/win32/fileio/maximum-file-path-limitation).
The test rejects changes to the layout and manifest. It cannot detect an
arbitrary instruction change or prove that runtime fixups are correct.

The exported Windows CLI compares protected filename suffixes without
ASCII case distinctions, ignoring trailing spaces and dots for this check.
This covers implicit modules and secondary import outputs. The shims step
reads an existing Rust source before removal and permits regeneration only
when it recognizes generated shims. Before creating an exact name ending
in dots or spaces, it also checks the ordinary Win32 spelling for a source
file. Diagnostics, removal and writes use the original spelling. The normal Linux build retains its own path rules.

The final compiler must reject unsupported proof commands, omitted
`--unproved`, a Linux-only input and a type error. The experiment does
not include the Rust proof interface in the compiler. End-to-end proofs
require separate work on the target model and the linked bytes.

## Checking the resulting programs

After all three stages finish, use an x64 Visual Studio developer PowerShell
in the exported tree. The mapping check assumes the experimental console
layout. See [its trust boundary](mapping/README.md).

```powershell
Set-Location C:\rt
$out = 'rattle\build\windows-native'
python -B tools/windows/check_mapping.py --antt C:\rt\antt\target\debug\antt.exe "$out\stage1.exe"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
python -B tools/windows/check_mapping.py --antt C:\rt\antt\target\debug\antt.exe --heap rattle/compiler/backend/runtime_windows/src/blobs.rt "$out\stage2.exe" "$out\stage3.exe" "$out\bank-3-dev.exe" "$out\bank-3-baseline.exe" "$out\bank-3-O3.exe"
if ($LASTEXITCODE) { exit $LASTEXITCODE }
python -B tools/windows/check_abi.py --antt C:\rt\antt\target\debug\antt.exe
```

The ABI test builds a DLL twice with MSVC, once as C and once as C++
with a C interface. The third-stage Rattle compiler builds each caller
in Dev, explicit `--baseline` and `-O3` modes. Each direction checks mixed integer and floating
arguments, stack arguments, a 24-byte structure passed and returned by
value, and synchronous callbacks. A separate link must reject a missing
export. AnTT checks the [outgoing stack layout](mapping/README.md)
of all six caller images. The regression also changes an immediate in
a copy of the C baseline executable and requires a proof failure. These
examples do not establish the complete calling convention.

## Checking Rattle contracts on the Windows host

After bootstrap, from the exported tree, run
`python -B -u tools/windows/prover.py` once in a fresh build. This uses
the third-stage compiler to generate the Rust wrappers for the compiler's
AnTT interface. Cargo builds those wrappers with the locked facade
dependencies as a Windows DLL. The disposable facade copy uses
`ArenaCapacity::LARGE` for the proof session, following the Windows
experiment at `8d3ca7598`. The default Windows capacity ran out of
binder and field names in `RattleGenerated.Source.Data`. The larger
tables reserve virtual address space and commit pages on demand.
The kernel checks and step limits are unchanged. The driver imports this DLL from its own
directory. Use an isolated, trusted build directory throughout. Do not
reuse artifacts across DLL or checker changes.

The proof driver checks **x86-64 Linux contracts** and refuses requests
for a Windows target or an executable verdict. It builds the call table
from the locked model sources, embeds the 37 stated libraries and checks
the full 41-library logic in a new directory. The test checks a function
returning the value its spec names. It then requires rejection of a
proof hole, a stale spec, a stale source and a fresh but false claim.
The new driver and the DLL themselves have no correctness theorem.
The host trusts the seed, the compiler, Rust shims, DLL, enabled AnTT
extensions and logic generation scripts. This experiment follows the
separate proof command approach in proposal 1659.

### Return-value experiment

The Linux fixture and the linked Windows exit proof share
`tools/windows/return_spec.antt`. Before the contract check the driver
captures the source and specification bytes. After the theorem succeeds
it checks both files against those snapshots. It hands the original
bytes to the Windows experiment before running the negative controls.
AnTT imports the specification as `WindowsMapping.Contract` and checks
the projected exit DWORD against its `expected` declaration. The
standalone replay uses the checked-in specification without rerunning
the Linux proof. A test changes only the expected value to 7 and requires
the unchanged Dev and Baseline images to fail at `exitRequest`.

This shares an input between two checks. It does not translate a Linux
theorem into a Windows theorem or establish that compilation preserves
the MIR contract. The Windows build adds a dual-target header and a dual-target
entry calling the function. Stage three builds three PE files with
`--unproved`. Each must exit silently with status 3. Baseline calls a
separate function. Its linked check requires both frames and the shared trap.

With the workflow's `winuser` input enabled, [linked_pair.py](linked_pair.py)
reuses each PE response file, changing only the target and output. The
same Windows stage-three compiler builds an ELF file locally. No ELF
execution, Linux host or WSL is required. The workflow pins the
[Qubitpage comparator](https://github.com/qubitpage/rattle-windows/blob/31a6c67d5a/rattle/tests/windows/proof/same_code.py)
and installs its hash-checked wheels in a separate Windows x64 environment.
It downloads only the script from the pinned commit because Git for
Windows rejects reserved names elsewhere in that repository even during
sparse checkout. The driver checks the normalized source digest before
passing the same bytes to the isolated interpreter.

Dev, Baseline and O3 must match 129, 132 and 130 functions respectively.
The only exceptions are the eight named platform routines listed in
`linked_pair.py`. The comparison must reject changing the inlined result
or redirecting the Baseline call. These are regression checks on the
linked samples. The comparator uses disassembly and heuristics for
address fields and anonymous code. It cannot transfer a theorem to PE.

For all three modes, replay from the exported rattle directory with

```powershell
$dir = "build/proof-host/return-sample"
python -B ../tools/windows/check_mapping.py --antt ../antt/target/debug/antt.exe --heap compiler/backend/runtime_windows/src/blobs.rt --return-sample "$dir/dev.exe" "$dir/O3.exe"
python -B ../tools/windows/check_mapping.py --antt ../antt/target/debug/antt.exe --heap compiler/backend/runtime_windows/src/blobs.rt --baseline-return "$dir/baseline.exe"
$env:RETURN_IMAGE = "$dir/dev.exe"
$env:RETURN_BLOBS = "compiler/backend/runtime_windows/src/blobs.rt"
$env:RETURN_ANTT = "../antt/target/debug/antt.exe"
python -B -m unittest discover -s ../tools/windows -p test_return_sample.py
```

AnTT checks the Dev/O3 constant-return bytes, relative target arithmetic
and text preservation under the mapping model. Python checks the launch
sequence, dispatch selector, handler and TerminateProcess import. Negative
tests change seven Dev and eight Baseline fields without executing any changed image. This follows
the linked-code comparison in community proposal 1704 at `5cb489f86`.
The check trusts the extraction, runtime bytes and x64 interpretation.
It does not prove the intervening execution, Windows process semantics
or preservation of the Linux contract by Windows code generation.

For Dev and O3, `leafExecution` checks the relative call, constant move and
return in a projection of the assembler's `Machine.antt` and `Loaded.antt`.
The projection retains RAX, RSP and memory. It reuses the selected clauses
for register updates, sign extension, calls, execution, destinations and
instruction preconditions. The image must fit below the model's 47-bit
user address limit. With eight accessible bytes below RSP, the return
target is the instruction after the call, RSP is restored and RAX is 3.
Only the pushed word may change in memory. The projection omits other registers,
flags, fault handling and the system exit path. The projection has no
general equivalence proof to the full assembler semantics.

The `leafFetch` theorem connects that result to the five bytes of the
relative call and the six bytes of the function in the linked PE.
It assumes the extracted file bytes, the resolved mapping of the text
section at the call and a pushed word disjoint from the image. It checks
E8 and its four little-endian displacement bytes before the push, B8
and its four immediate bytes after the push, and C3 after the move.
Changing either body opcode must fail both the original byte check and
this fetch check. A bad value or call target prevents the execution
lemma from being proved, so both the fetch and exit lemmas remain unchecked.
A separate test reverses only the four file bytes for the relative displacement,
leaving the decoded operand unchanged. The fetch lemma must fail and the
exit request must remain unchecked.

These three encodings follow the assembler's `specs/Encoding.antt`.
The model assumes x64 mode, executable text, valid writable stack access
and no interference. It does not verify a general x64 decoder, prove that
startup reaches this call or derive Windows process behavior.

In Baseline, let `s` denote RSP on entry to main and `limit` denote R15.
The checked prologues save RBP and subtract 80 bytes from the new frame
pointer. The outer candidate is `s - 88`. A return address and the second
saved RBP put the inner candidate at `s - 184`. AnTT checks both guard
targets, the nested call, the immediate 3, spill bounds and frame restoration
arithmetic. With addresses in the nonnegative signed range and 184 bytes
available both comparisons pass. With 88 through 183 bytes the inner guard
branches to the trap. With less than 88 bytes the outer guard branches
to the trap. The natural-number frame bounds assume subtraction does
not wrap. The separate branch calculation uses the assembler's 64-bit
`wrap` and `flip_sign` from Machine.antt and projects the signed
`CMP` and `JL` onto the candidates at depths 88 and 184. For a stack
pointer and limit in the nonnegative signed range, even a candidate
that wraps below zero compares less than the limit. Replacing signed
comparison with unsigned comparison must fail the trap proof.

The branch lemmas compare the taken RVA with the trap using the linked
forward displacements. On the normal path `exitRequest` also requires
both projected guards to fall through. Python pins the instruction
patterns including the zero extension and trap. The branch calculation
assumes execution reaches each comparison with the stated candidate.
It does not prove that an earlier frame write succeeds, model a fault
or execute the trap handler.

For the normal path, the Baseline mapping project rechecks the little-endian
load and store definitions from the assembler's `specs/Machine.antt` and
the corresponding lemmas from `lemmas/Bytes.antt`. The source ranges and
SHA-256 digests in `stack_memory.py` pin these excerpts after newline
normalization. Review any upstream changes before updating the pins.

For arbitrary initial bytes, the model pushes the two return addresses
from this image, saves both frame pointers and spills the result twice.
It checks both saved frame pointers and continuations at their respective
returns, the inner reload and the outer reload after zero extension.
The tests reject a model where the outer spill and reload alias the saved
frame pointer. They also check that source drift in either excerpt stops
generation. These claims assume the decoded instruction effects, valid
stack access and no intervening writes. They do not establish an execution
trace from the entry point or a Windows executable theorem.

### Exit request in the return fixture

For Dev and O3, `exitRequest` derives the result by applying `leafFetch`
to the same file, base, initial core and import replacements used for
the exit check. It assumes the initial eight import bytes at the
absolute slot agree with the resolved image. It proves that pushing
the return address preserves them and reads the word from the resulting
memory. The projected move and return do not change memory. Changing
only the exit theorem's immediate-byte premise from 3 to 7 must fail.
For Baseline the exit theorem applies `baselineMemory` under the stack
limit, frame pointer and image bounds. The initial eight import bytes
must agree with the resolved image, and the whole image must be disjoint
from the frame interval [s − 184, s + 8), where s is the incoming stack
pointer. The result and import word are read from the same memory after
all six writes. The `stack_keeps` regression permits a one-byte overlap
with the outer return address and requires AnTT to reject the claim.
The normal Baseline exit proof requires the initial text mapping and
104 file bytes. The projected reads cover the five-byte call, 51 bytes
of main and 48 of its callee, through each RET. The unused UD2 suffixes
and the trap are outside this path. Each store splits the reads into
a new memory state. Returning from the callee does not write memory,
so its final instructions and the caller's conversion and spill share
one state. The last state must equal the memory used for the result
and import reads.

AnTT checks the fixed encodings and little-endian operand bytes at
these addresses. Changing only one file premise for the nested call
must fail `frameFetch` and prevent checking `exitRequest`. The path
and write order are supplied by the projection.

The Baseline exit theorem also applies the assembler's projected
instruction semantics to both calls, both frame setups, the immediate
move, the byte zero extension and both epilogues. The two relative
call targets and both return PCs must be user addresses under the
assembler's 47-bit bound. The comparison and conditional jump in each
prologue use the separate signed guard lemmas above. The normal-path
register proof starts before the first call with arbitrary RAX and RBP
and RSP equal to s + 8. It checks both RET destinations, restores the
initial RSP and RBP, and leaves RAX equal to the linked immediate and
memory equal to the stack model's final state. Changing only the RSP
restore from RBP + 8 to RBP must invalidate the epilogue proof.

For each of the 26 instruction positions, `decodeFrame` takes bytes
from the corresponding memory state and returns a length and an
operation. AnTT checks both against the normal path. Only bytes within
the instruction are used to prove each result. Four-byte operands are
reconstructed in little-endian order. The fixed-register operations
use the same instruction constants as the register proof. CMP and JL
have separate tags for the signed guard checks. Changing the decoded
RSP restore alone must fail the fetch theorem even when the execution
model and PE stay unchanged.

For every decoded instruction, `frameNext` must reach the next fetch
or the final caller continuation. It adds the decoded width to the PC
and applies the projected assembler destination rule. Both RETs read
their return slots after the preceding writes. Each JL uses the signed
limit comparison for that frame. The comparison tag falls through.
Shifting the destination rule's next PC by one must break the fetch
theorem and block the exit claim.

Each JL uses RAX from the two projected LEAs starting at the post-CALL
stack pointer. For both frames the checker equates the signed comparison
of that register against the supplied R15 limit with the wrapped depth
test. This equality also covers a candidate below zero when the stack
pointer after CALL is small. Substituting RBP must fail the equality
even when both registers would allow the normal path to continue.

The exit claim now includes both pre-CMP snapshots. Starting at RSP
equal to s + 8, the projected CALL, saved RBP and two LEAs produce
RSP equal to s in the outer frame and s − 96 in the inner frame.
The inner CALL starts from the result of entering the outer frame.
Each snapshot checks RBP, RAX, the same memory used for instruction
fetch after saving RBP, and the comparison result used by JL.
Substituting the outer RSP in the inner snapshot must prevent the
exit claim. The initial register values and R15 limit remain inputs.
The checker does not model individual CPU flags.

At each JL, hold the normal path's memory and stack pointer fixed and
vary the limit independently. When the candidate is below that limit,
the decoded taken edge must reach the common trap. Both memory snapshots
must contain the linked INT3 and UD2 bytes there. A one-byte shift of
the taken edge or a change to the file premise for the last trap byte
must break the fetch proof. This conditional check does not establish
reachability with that limit, validity of earlier stack writes under a
different limit, or Windows exception handling.

For each RET the checker applies the assembler's `CanExecute` rule to
the state after the spill, reload and register restores. The word at
the restored RSP must be a user address. The trace identifies that
word with the nested continuation or caller continuation, respectively.
Both addresses are within the mapped image below 2^47. Reading the
adjacent word only in the precondition must block the exit claim.
This check leaves stack accessibility and target permissions as
separate obligations.

The decoder covers only these encodings given byte-valued inputs.
The generator still selects the path and the memory state for each
instruction. This does not establish a general x64 decoder, a hardware
refinement, access permissions or absence of faults.

The exit theorem checks 353 instruction bytes starting from post-return memory.
The first ten encode MOV RDI,RAX, MOV EAX,231 and the handler's
MOV EDX,EDI. The projection saves the returned RAX in RDI before setting EAX from the
four immediate bytes. AnTT checks that EAX is 231 and EDX, the low
32 bits of the saved result, satisfies the shared specification. WinUser replay
uses that EDX value and the decoded RCX handle. The next 16 bytes
encode MOV RCX,-1, CALL [R15+432] and the fallback UD2. AnTT checks the
opcodes and register operands, sign-extends both 32-bit fields and
requires the all-ones handle and the TerminateProcess displacement.
The eight-byte read must match the loader's replacement bytes at
offset 448. Python independently checks the DLL, name, expected
instructions and pinned runtime. Tests modify model inputs after those
checks to detect an earlier branch matching 231, a handler that copies
EAX instead of EDI, the wrong handle or destination register, a call
through R14, a shifted import and a changed trap instruction.

Another 40 bytes cover the RIP-relative LEA, the first 29 bytes of
dispatch and the LEA into R15. The displacement must be forward and
locate the runtime cell. With the fixed opcodes and operands checked,
the projection reads the TLS index from cell + 8 and the Windows stack
top from GS base + 0x1480 + 8 times the index. The exchange puts that
top in RSP and restores the cell in RCX. For an index below 64, space
for the TLS slots within the address range and a top of at least 448,
the last byte of the chosen slot fits and the new RSP plus 448 recovers
the top. Adding the decoded call displacement to the projected R15 must
reach the same import slot used by the loader check.

The 146 bytes between SUB and LEA encode 13 eight-byte
register saves and six 16-byte MOVDQU stores. Python supplies the fixed
register and offset schedule, including R11 for the saved stack pointer.
AnTT checks each instruction against memory after all previous writes.
For arbitrary register values and a 448-byte stack frame disjoint from
the image, the projected stores preserve every byte outside the frame.
After the last store, text still agrees with the file and the eight-byte
termination import still agrees with its pre-store value. Tests change
the register, displacement and transfer direction. A separate test keeps
the bytes unchanged and moves a projected store past the frame boundary.

The 141 bytes after the import LEA contain 15 CMP EAX and JE pairs.
AnTT checks the path both on the post-return snapshot and on the memory
after the last register save. It sign-extends the first twelve imm8
operands to 32 bits and reads the last three imm32 operands in little
endian order. Each JE must use a forward rel32 displacement. The first
fourteen comparisons must fall through to the next pair. Only the last
one may branch to exit_group. The successor values are image offsets.
A test makes the earlier 202 case match 231 and jump to the same handler.
Checking just the final destination would accept that change.

For the seven-byte indirect CALL, AnTT models the eight-byte push
on memory after all 19 register saves. As in `tls_stack`, assume an
aligned Windows stack top of `16 * blocks` below 2^64, with at least
33 blocks. Assume the 520 bytes below that top are disjoint from the
image and the TEB slot array lies outside the image. Start with a
successful TlsAlloc result whose low 32 bits are below 64 and a thread
block 64 bytes below the aligned top. Assume the eight bytes immediately
before the IAT and the eight bytes in the selected GS slot agree with
their post-startup values immediately before the sample call. Require
the selected GS slot to be outside the Rattle stack write range. The
index cell is inside the already disjoint image. AnTT proves that the
caller's push in Dev and O3 or all six Baseline writes preserve both
ranges through return. The two startup stores and little-endian loads
then recover the index and thread block pointer at dispatch.
The dispatcher's TLS read and 448-byte subtraction then determine
the pre-call RSP. AnTT derives its alignment and room for the push.
The saved continuation must point to the fallback UD2. Entry RSP is
eight modulo 16. The 32-byte shadow space ends before the first spill.
The push preserves all bytes at and above the old RSP and the termination
import still holds the loader's replacement word. These are stack and
import conditions for the [WinCall entry model](https://github.com/rattle-foundation/rattle/blob/7648dfaa94/win-model/win-call/antt/WinCall/Before.antt#L116-L133).
The proof does not establish the full WinCall Starts relation.

The projection assumes the store semantics for this schedule, successful
control transfer, a valid GS base and TLS contents, accessible stack
memory and no faults. It does not derive register values from hardware
execution. Dispatch must preserve RCX until LEA, RDI until the handler
and the selector until its comparison. Memory stability beyond these
stores and the loader binding remain assumptions. The proof does not
establish that the replacement pointer names the real API, that the API
succeeds or that Windows reports this exit code. Native execution tests
the last property separately.

### WinUser exit replay

With the manual workflow's `winuser` option, the proof host also replays
a single termination event per return fixture. To run this on a fresh
Windows export, add `--winuser-exit PATH` to the prover command. PATH must
be a Git checkout containing the WinUser tree pinned in `winuser.py`.
The workflow fetches revision `b52d69f191` into the original checkout.
Set `WINUSER_REPOSITORY` to the same checkout for the negative replay test.

The runner hashes each PE before checking, verifies its identity before
execution, and pairs the digest with the process status. The replay
rechecks the bytes against the digest. AnTT checks the existing exit
request together with the WinUser rule for starting TerminateProcess on
the current process. It asks whether the model permits the observed DWORD.
Tests reject a changed image, an invalid DWORD and a substituted status
of 2 for the fixture that returns 3. The model also rejects a zero handle.

This uses the unmodified Foundation rules in a temporary project. A
single event from the initial model state does not establish the actual
API trace, the success of every Windows termination request or a theorem
for arbitrary programs. As elsewhere, use an isolated trusted directory.

## Local compiler preview archive

Run `python -B tools/windows/package.py COMMIT` after the bootstrap,
using the full commit ID of the source checkout used for the experiment.
The command requires Windows. It produces a ZIP and a SHA-256 sidecar
under `rattle/build/windows-native` after testing Dev, baseline and optimized
builds in a separate temporary directory with a restricted PATH.
The test runs [the preview installer](INSTALL.md) with the digest of a second
identical archive. It checks each installed file against the build inputs
and uses Windows PowerShell to compile an example with the seven
packaged libraries. It moves the installation to a different path containing
spaces and Unicode, repeats all three builds, and checks executable bytes
and program output for each mode. This comparison covers the packaged
example. External source paths can still appear in compiler output.
The packaging test runs on the same operating system as the build.

This archive is limited to the unproved compiler. The proof driver and
its DLL are experimental and stay outside the archive. No release is
published by the workflow.

### Rebuild the preview on a second Windows x64 VM

Select `reseed` when dispatching `windows-bootstrap.yml`. The first VM
uses the pinned external seed and transfers the unproved archive as a
one-day workflow artifact. A different VM checks the archive against the
builder's digest, verifies the installed contents and requires the same
source revision. It uses the installer from its own checkout. It repeats
the source export, runtime and AnTT builds, three compiler stages and
packaging with the installed compiler as its only compiler seed.
Both the optimized compiler and the complete ZIP must match byte for byte.

Both builds use the same export path and toolchain pins. This checks
whether the kit can reproduce itself across hosts. It still trusts the
first seed and the workflow. The rebuild downloads build dependencies.
Only the separate installation smoke test runs without network access.

## Runtime smoke tests

Run `python -B tools/windows/check_runtime.py --antt D:/rt/antt/target/debug/antt.exe` in the exported tree
after bootstrap. The script uses the everyday and soak programs in `rattle/tests/windows`
from Qubitpage’s proposal #1704 (`5cb489f86`), compiled with target checks in Dev, explicit `--baseline` and `-O3` modes.
Each runs in a fresh temporary directory. The first checks 17 results
including accented arguments and filenames, filesystem errors, clocks,
mutexes and 200 MiB of allocation. The harness compares all 17 lines in order, then
runs the program again with `panic`. Windows must exit 101 with empty
stdout and the requested panic message on stderr. The second runs six workers for five
seconds with repeated allocations, files, channels and local TCP echo.
It must report a positive number of completed rounds with zero failures.
This short test does not measure memory growth or cover allocation
failure. No external network connection is required.

### Unnamed stream pairs

The preview implements `UnixStream::pair()` over private IPv4 loopback
TCP sockets. Both endpoints use exclusive ephemeral binds on 127.0.0.1.
The runtime checks the accepted peer before returning either descriptor.
A connection from an unrelated client causes setup to fail. The runtime
waits up to five seconds for a nonblocking connection and reports both
addresses as unnamed. A write after the final peer descriptor closes
returns a broken pipe error.

This requires local TCP access and available ports. TCP buffering,
resource limits and concurrent close timing can differ from Linux.
Named Unix sockets, descriptor passing and datagram pairs remain
unsupported. There is no Windows socket theorem.

The native runtime checks also compile the existing `net/threads` and
`net/sockets` cases for Windows and compare their complete outputs in
all three modes. A separate 32-round test exercises cloned descriptors,
nonblocking reads, half-close, reverse traffic and descriptor reuse.
Set `STREAM_PAIR_CC` to an x64 host Clang executable when running
`test_build_runtime.py` to exercise setup failures with simulated Winsock
calls. The workflow uses its pinned Windows compiler for this test.

### Loopback multicast

The x64 runtime requests UDP port-unreachable reports after a successful
connect and disables them at creation and after a successful AF_UNSPEC
disconnect. This is best effort if the provider rejects SIO_UDP_CONNRESET.
A UDP send or receive reporting WSAECONNRESET returns ECONNREFUSED. TCP retains
ECONNRESET. The [community loopback cases](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/test/rest.h#L49-L72)
exercise both connected and unconnected sends to a closed local port.

A stream send reporting WSAECONNABORTED returns EPIPE. The receive and
SO_ERROR paths keep their existing mappings. The [community TCP cases](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/test/rest.h#L72-L101)
cover a refused nonblocking connection, a 100 ms receive timeout followed
by a successful transfer through a duplicate, and sends after peer close.

For IPv4 UDP sockets bound to 127.0.0.1 the runtime requests loopback
multicast routing if Winsock reports no selected interface. It serializes
that decision with explicit interface updates. A failed query or update
leaves the successful bind intact. The host must support local multicast.

On a cold host the first IPv4 multicast send can return WSAENETUNREACH
before any local membership. Only for a datagram with a loopback source
and loopback multicast interface, the runtime briefly joins and leaves
the destination group on a private socket and closes it before retrying
once. This can initialize host routing for other processes. It never
changes the sender's TTL or group membership. Failed setup preserves the
original send error. A failed retry reports its own error.

Datagram connect, bind, sendto and setsockopt retain the socket across their
Winsock calls. A concurrent close frees the descriptor slot for reuse
but defers closing the native socket until the last such operation returns.
The descriptor lock protects the active list and is released before I/O.
Closing a datagram socket scans the outstanding operations. This does not
change lifetime handling for other socket operations.

The network acceptance test compares the initial unicast TTL in
`net/options.rt` against an independent loopback socket on that host.
Every remaining value, including the multicast TTL and the received
datagram, uses the original fixture. The standalone comparison still
uses the original Linux output including the initial TTL.

## TLS index at startup

The preassembled x64 startup routine now executes `mov eax,eax`
(`89 c0`) immediately after the indirect call to
[TlsAlloc](https://learn.microsoft.com/en-us/windows/win32/api/processthreadsapi/nf-processthreadsapi-tlsalloc).
This makes the unsigned DWORD result explicit before the runtime
uses RAX for 64-bit addressing. The [Windows x64 return convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention#return-values)
leaves unused register bits unspecified. The subsequent comparison
still rejects indices at or above 64. Direct access to the first 64
TEB slots remains a platform assumption.

The local `prestart.S` includes the instruction after the TlsAlloc
call from proposal 1704 at `5cb489f86`. This inserts two bytes at offset 50 of the
original 937-byte routine. The current startup also measures the argument and environment storage described below. The bootstrap checks the
linked sequence in stages 2 and 3 and all nine bank programs. The
external seed supplies the runtime in stage 1, so the stage 1 executable
itself is outside this check. In addition to the byte regression,
the workflow applies the [conditional AnTT return model](mapping/README.md#return-from-tlsalloc)
to stages 2 and 3 and the three final bank images.

## Argument and environment storage on x64

Startup reuses the [community two-pass conversion](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/prestart.S#L102-L131).
It measures every argument, the environment and the extra copy of the
program name before installing pointers. Paired UTF-16 surrogates become
a single UTF-8 character. Lone halves keep their three-byte spelling.
File lookup, directory entries and link targets use the same
[WTF-8 conversion](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L297-L338).
Lookup rejects malformed sequences and adjacent high and low halves
encoded separately. Console conversion remains unchanged.

The first allocation remains 64 MiB. When strings with headroom or
their pointer table exceed 1 MiB, startup releases that unused block and
allocates enough space for both plus 63 MiB of stack. The Windows call
stack remains separate. Failure to obtain the input, grow the stack or
encode a string stops startup with status 1. The Windows test runs the
assembly with injected failures and a child with 40 real environment
variables of 30,000 three-byte characters each. Following the
[community child-process check](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/test/faults.h#L311-L320),
scenarios 9 and 10 force a replacement allocation failure and a release
failure respectively. They use the real Windows GetStdHandle, WriteFile
and ExitProcess calls. The parent checks status 1, empty standard output
and the complete 66-byte diagnostic on standard error including CRLF.
The PE mapping checks
still cover the initial allocation and CPU branches. They do not prove
the subsequent resizing or encoding loop.

## Heap segment alignment on x64

The segment allocator in `library/heap/src/vacant.rt` retries an
unaligned mapping by adding the excess above the previous 2 MiB
boundary to its length. This works best when the next mapping ends
at the same address. For private anonymous requests from 2 MiB minus
16 bytes up to but excluding 4 MiB, the dispatcher asks VirtualAlloc
for top-down placement. This includes other anonymous requests of
those sizes. Thread stack requests retain the default placement.
The existing allocator fallback still handles gaps and races.

The native bootstrap compares the complete output of
`tests/library/pointers/heap/rebuild.rt` against `rebuild.stdout` in
all three modes. This includes the adjacency threshold, concurrent
allocation and reclamation, and a large allocation across rebuilds.

## Native x64 file links

The experimental dispatcher uses CreateSymbolicLinkW, CreateHardLinkW
and FSCTL_GET_REPARSE_POINT. Creating symbolic links needs the Windows
privilege or [Developer Mode](https://learn.microsoft.com/en-us/windows/win32/api/winbase/nf-winbase-createsymboliclinkw).
The runtime returns a permission error if the host denies creation.
It chooses directory links for targets that are already directories
relative to the link's parent, and file links for missing targets.
The directory probe ignores trailing separators while the stored symbolic
target retains them.
A dangling file link cannot later become a directory link automatically.

The read operation supports relative symlinks and drive-qualified targets
in the runtime's /c/ form. It converts the counted target to UTF-8 before
truncating, without adding a terminator. The standard library reserves
4096 bytes including the terminator. Creation and reads reject targets
above 4095 UTF-8 bytes with ENAMETOOLONG. Link metadata can still
report the full encoded length of an external target. Junctions and UNC targets are
outside this model. Only zero flags are accepted for linkat. The native
tests exercise real link operations in temporary directories. The runtime
does not yet have a Windows filesystem theorem.

### Observe x64 mappings in a Rattle process

The native runtime check compiles `page_observation.rt` with stage 3 in
Dev, baseline and O3. The fixture calls the core page operations with
lengths just below and at each heap selector boundary. It calls
`kernel32.dll:VirtualQuery` on its own mapping to check the reservation
base, committed private read/write pages and rounded length. Immediately
after returning the whole mapping it checks for MEM_FREE. A decommitted
reservation would fail that check. The single-threaded fixture assumes
no intervening reuse of the address before the query. Sequential probes
may reuse a released address.

These snapshots exercise the linked runtime. They do not observe the
VirtualAlloc flags or individual intermediate API calls, model
VirtualQuery in WinUser or prove the executable.

The runtime check requires the native AnTT checker. It checks the three
images against the linked heap selector before execution. The fixture
reports ten decimal fields per pair of queries. They give the requested
size and address, committed extent, region base, allocation base, packed
state and protection, type, then the free region base, extent and state.
The checker validates four rows per image in order. It passes only parsed
integers to a separate AnTT project using the local mapping mounts.

`page_query.antt` models the owner lookup in `allocation_of` for these
snapshots. A failed query yields zero. For a free region the owner is
zero for every possible value of the undefined allocation base. For
each observed pair AnTT checks the committed owner and attributes,
the page-rounded length and the free interval. The coverage lemma
applies to every byte of the request. These are conditional statements
about the reported records. They trust the fixture, successful 48-byte
queries, field decoding, native nat extension and OS observations.
They leave concurrent reuse, partial unmaps, other addresses and
instruction-level correctness of the query routine open.

### File descriptor access in the x64 preview

The runtime checks the open mode of regular files, pipes and the emulated
`/dev/null` before scalar and vectored I/O, even for an empty request.
Reads on a write-only descriptor, writes on a read-only descriptor,
and I/O using `O_PATH` return `EBADF`. The exact path `/dev/null` and
its descriptor report a character device with major 1 and minor 3.
The runtime supplies these values for Rattle's Linux-compatible interface.
A seek before the beginning of a file reports `EINVAL`. Truncating a
read-only regular file or a non-file descriptor reports `EINVAL`. A
path-only descriptor reports `EBADF` for truncation. These checks adapt
the [community file error cases](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/test/faults.h#L404-L425).

### Exact file names and long paths on x64

The adapter uses [the community verbatim path approach](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L429-L483)
for drive-relative paths, components ending in a space or literal dot,
and paths reaching 248 UTF-16 units including the current directory.
It resolves separators, single dots and parent components lexically.
A parent component cannot remove a drive or UNC share root. The completed
drive or UNC path gets an extended prefix before the filesystem lookup.
For example, removing `keep.` leaves `keep` alone.

The runtime keeps explicit Win32 namespaces and symlink target text
separate. Following [change_folder](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L2245-L2255),
chdir rejects a name ending in a literal dot or space with EINVAL to
avoid changing into a trimmed sibling. Ordinary directory changes still
depend on Windows support for the resulting length. This does not lift
limits on compiler checkout paths, launcher paths, std buffers or external
tools. A mock checks UNC conversion without contacting a live share.

### DOS device names on x64

Lookup adapts the [community device check](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L276-L295).
For candidate final components, the adapter asks GetFullPathNameW about
the entire path before accessing it. A DOS name resolving to a device
returns EACCES. Names such as config and nulls remain ordinary files.
A failed or incomplete query leaves the normal lookup and handle checks
in place. The probe skips explicit Win32 namespaces, literal NT child names
relative to a directory handle and the stored text of a symbolic link.
The separate /dev/null mapping remains available.

### Path errors and null device access on x64

Following the [community path error translation](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L340-L355),
a failed Windows lookup that reports a missing path checks its parent
components, nearest first. An existing ordinary file in the middle
returns `ENOTDIR`. Missing parents still return `ENOENT`. For a reparse point
the probe follows the target before classifying it. A dangling link or a
failed target probe keeps the original `ENOENT`. The diagnostic
probe can observe concurrent directory changes after the original failure.
The exact virtual path `/dev/null` allows existence, read and write
checks and rejects execution.

### Redirected standard devices on x64

Following the [community standard stream checks](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L181-L194),
the runtime queries console mode on inherited character handles. An access
denial keeps the console path for write-only consoles. Other non-console
character devices use ReadFile and WriteFile with a temporary duplicate
during blocking I/O. The descriptor records nonblocking status across
copies without changing pipe mode. This does not configure serial port
timeouts. The native test gives a child process NUL as stdin and stdout
and checks EOF, writes, descriptor copies, metadata, seek and polling.

### Current executable on x64

The standard library reads `/proc/self/exe`. The x64 runtime implements
this exact virtual link for readlink and readlinkat with
[the community GetModuleFileNameW approach](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L2214-L2229).
The result uses the same drive and UNC root conversion as getcwd.
A network path uses `/unc:/server/share/file` so the standard library
recognizes it as absolute. This prefix was previously invalid on Windows.
A double leading slash retains its existing local drive meaning.
The runtime converts the full name to UTF-8 before copying a caller-sized
prefix without a terminator. It rejects names of 4096 bytes or more,
matching the existing limit for filesystem link targets.
This does not provide a general proc filesystem. The native check
reopens the returned path from another directory and reads the MZ signature
at the start of the DOS header.

### Temporary files on x64

When `TMPDIR` is unset, the standard library returns `/tmp`. Following
the [community path conversion](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L394-L402),
the runtime resolves this component through `GetTempPathW` at each lookup.
Use `/c/tmp` to name the tmp directory at the root of drive C explicitly.
Relative `tmp` and names like `/tmpnot` keep their usual meaning. A failed
temporary directory lookup returns an error before opening a file.
The native test sets TMP inside its process and checks creation, reading
by the Windows path, directory-relative open, rename and removal.

### Truncation at open on x64

Following the [community open implementation](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L791-L823),
the runtime opens existing hidden and system files before applying
`O_TRUNC`. It checks the handle and reserves a descriptor before changing
the length. For `O_RDONLY | O_TRUNC` it temporarily requests write access
through `ReOpenFile` on the same file. The returned descriptor stays
read-only. A path-only open ignores creation and truncation flags.
The Windows test checks the length through another hard link and reads
back the hidden and system attributes.

### Replacing names on x64

The runtime checks directory attributes and reparse tags before replacement.
A directory symlink or junction counts as a link. If
MoveFileExW denies access to a replacement between existing names of
the same kind, it retries with [FileRenameInfoEx](https://learn.microsoft.com/en-us/windows/win32/api/winbase/ns-winbase-file_rename_info).
The runtime never deletes the destination as a separate step. A reader
holding the old file with delete sharing keeps its original contents.
The retry requires filesystem support for POSIX replacement. The initial
path checks cannot exclude concurrent changes by other processes.

The [community directory cases](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/test/rest.h#L178-L186)
exercise empty and nonempty targets. RENAME_NOREPLACE skips the retry.
Unsupported renameat2 flags return EINVAL.

### Removing read-only names on x64

After an access-denied result, the runtime opens the name with delete
and attribute-read access without following the final reparse point.
It checks the type on that handle. For a read-only entry or a directory
link being unlinked, it requests FileDispositionInfoEx with POSIX deletion
and the ignore-read-only flag. It leaves shared attributes untouched.
If Windows denies delete access or the volume rejects the operation, the
runtime reports an error. Nonempty directories must remain intact.
The [community removal cases](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/test/faults.h#L359-L380)
are extended here with a second hard link and a directory link.

### Nonblocking pipes on x64

Following the [community pipe cases](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/test/rest.h#L127-L142),
the runtime resolves kernel32.dll's SetNamedPipeHandleState dynamically for
pipe2 with O_NONBLOCK and for F_SETFL on a pipe. Duplicate descriptors
share the mode of one endpoint. Each descriptor keeps its own close-on-exec
flag. A missing API returns ENOSYS. If either endpoint fails during setup,
both are closed and the caller's descriptor array stays unchanged.

Each scalar or vectored pipe transfer duplicates the handle while holding
the descriptor lock, releases the lock before I/O and closes the private
handle after the last transfer. This keeps a retry on the original pipe
even if another thread replaces the descriptor.

A nonblocking empty read with a live writer and a full write that makes no
progress return EAGAIN. Closing the last writer allows a drained pipe to
return EOF. The runtime retries large writes in smaller pieces while keeping
requests up to 4,096 bytes together. For those smaller requests the runtime
queries WriteQuotaAvailable through ntdll.dll's NtQueryInformationFile
before writing. A runtime-wide lock serializes nonblocking pipe writers
through the quota check and transfer. A mode change during a read or a
blocking write on the same endpoint, including through a duplicate,
returns EBUSY. Retry after the transfer completes. Requesting the
current mode succeeds without calling Windows. Writers outside the runtime do not
participate in this lock.
The direct-import checks do not cover these dynamic APIs.

### Pipe readiness on x64

The runtime adapts the [community poll loop](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/emu.c#L1552-L1642)
for poll and ppoll. A read end reports available bytes and reports hangup
when the writer closes, including while bytes remain. A write end reports
space for a 4,096-byte atomic request or an error if the reader is gone.
The runtime duplicates pipe handles and any sockets in the same wait
before unlocking the descriptor table. The wait observes these handles
even if a descriptor number is reused.

With pipes present, waits grow from 1 to 16 milliseconds between probes.
A performance counter tracks elapsed time. Socket-only waits still use
one WSAPoll call. This is a sampling loop. It cannot promise a strict
deadline when another thread has synchronous I/O pending on a pipe.

### Window messages on x64

The window procedure queues 1,024 messages inline. When full, the queue
doubles in size up to 1,048,576 messages (32 MiB of event data). If
allocation fails or the limit is reached, the queue drops the incoming
message and keeps pending messages in order. The native test sends and
reads back 5,000 messages through a message-only window, adapting the
[community regression](https://github.com/vromanov/rattle-windows/blob/ac1b43c499/rattle/compiler/backend/runtime_windows/asm/test/rest.h#L195-L212).

### Duplicating descriptors on x64

`dup`, `dup2`, `dup3` and both `F_DUPFD` variants preserve the source
kind. The latter two honor the minimum slot. Duplication prepares the
new handle before replacing an occupied slot. Directory aliases share
the path and listing cursor. Copies of the in-memory hosts and resolver
files consume one stream, including after the original descriptor closes.
The last close releases the shared buffer.

`F_GETFD` and `F_SETFD` track the close-on-exec bit per descriptor.
This describes the emulated table only. It does not add an exec syscall
or change the inheritance policy for Win32 child processes.

### Nonblocking socket duplicates on x64

Changing the socket mode with `F_SETFL` or `FIONBIO` updates the
`O_NONBLOCK` bit on all duplicates after Winsock accepts the change.
A failed change leaves the cached flags intact. If setting the mode on
a new or accepted socket fails, the runtime closes that socket and
returns the mapped error before publishing a descriptor.

The Windows multicast probe enables nonblocking mode through a duplicate,
checks the original for WSAEWOULDBLOCK on an empty receive, then restores
blocking mode through the original and checks the duplicate's flags.
This exercises a local UDP socket. Other providers need separate evidence.

### Positioned I/O on x64

The Windows adapter rejects negative offsets with EINVAL before looking
up the descriptor or transferring data. The [Linux vector v2 calls](https://man7.org/linux/man-pages/man2/readv.2.html)
`preadv2` and `pwritev2` accept one exception. Offset -1 uses the current
file position and advances it by the number of bytes transferred. Pipe
and device transfers in this mode release the descriptor lock before I/O.

### Appending to regular files on x64

For each synchronous [WriteFile](https://learn.microsoft.com/en-us/windows/win32/api/fileapi/nf-fileapi-writefile)
on an append descriptor, the runtime sets both offset words to all ones.
Windows selects the end of the file during the write. Positioned writes
on these descriptors follow Linux append behavior and restore the file
position. A vector or a request split across multiple writes can still
interleave with another writer between calls.

`F_SETFL` changes `O_APPEND` for all duplicates of the same open file.
Independent opens keep their own flags. The Windows link workflow tests
positioned writes, truncation and flag changes, then checks every record
from two processes appending 5,000 distinct records each.

### Flushing regular files on x64

Both `fsync` and `fdatasync` use `FlushFileBuffers`. A failed flush reports
the mapped system error, including disk full. If a read-only handle gets
access denied, the runtime tries `ReOpenFile` with write access on the same
file and closes that temporary handle after the retry. If the lookup or
reopen fails, the caller receives an error. A file opened with `O_PATH`
rejects both requests. Directory durability remains outside this check.

### Updating file times on x64

`File::set_times` supplies an empty path and `AT_EMPTY_PATH`. The
runtime updates the existing file handle, so renaming the file cannot
redirect the update. The handle must allow attribute writes. Omitting
one timestamp preserves it. Omitting both skips the Windows write.
Requests for the current time use a single clock sample for both fields.

The runtime rounds down to 100 ns ticks, including before 1970.
It rejects out-of-range values and an explicit time that would encode
as zero, which Windows reserves for leaving the field unchanged.
Filesystem precision can be coarser. The Linux nanosecond and numeric
ownership expectations in `tests/library/paths/attributes.rt` remain open.

### Directory entries after a rename

For a single child name, DirEntry metadata uses the open parent as
[RootDirectory](https://learn.microsoft.com/en-us/windows/win32/api/ntdef/ns-ntdef-_object_attributes)
with [NtOpenFile](https://learn.microsoft.com/en-us/windows/win32/api/winternl/nf-winternl-ntopenfile).
The runtime resolves this API and RtlNtStatusToDosError through the loaded
ntdll module. Missing functions return ENOSYS. The native test moves the
parent, recreates the original directory and checks a file and a symlink
through the original descriptor. Multi-component lookups and other path
operations still use the saved directory spelling.
