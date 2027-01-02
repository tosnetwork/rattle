# Windows x64 image mapping

Copyright 2026 TOS Network

This is a partial model of the console layout in
[proposal 1704](https://github.com/anthropics/rattle/blob/5cb489f86809b923fb2d2fa3ad480b9d547190c9/rattle/compiler/backend/codegen/targets/src/pe.rt).
The model treats file contents as a function from byte offsets to cells.
AnTT proves the following properties for every layout satisfying the
inequalities in [Layout](src/Lib.antt).

- Text reads the file at the same offset. Every text offset lies in the file.
- The virtual tail of writable data reads the supplied zero cell.
- Import cells read their own raw range after the file-backed data.
- At any base where the image fits in the 64-bit address space, the entry
  address fits and reads the linked entry cell.
- Replacing any or all import cells leaves all text cells unchanged.

## Runtime cell before entry

The first 16 bytes of `.idata` hold the runtime state pointer and TLS
index. The emitter initializes both words to zero. The PE checker requires
16 zero bytes at the raw section offset and the IAT to start immediately
after them. It rejects a change in either word, even if the import tables
still match.

The broader `resolve` model permits changes throughout the import section.
For the runtime cell, `bind_iat` restricts replacement to the half-open IAT
range. The `runtime_cell_zero` theorem proves that all 16 cells retain the
supplied blank value after mapping and this restricted replacement.
Each image instantiates the theorem with its own file offset, import RVA,
IAT address and size. Python checks the zero-byte premise against the file.
AnTT assumes this premise and the modeled loader behavior. It does not
establish what a real loader or a DLL initialization routine writes.

## Entry address calculations

The image checker also requires the runtime entry prefix from
[the emitter](https://github.com/anthropics/rattle/blob/5cb489f86809b923fb2d2fa3ad480b9d547190c9/rattle/compiler/backend/runtime_windows/src/lib.rt)
and [the startup assembly](https://github.com/anthropics/rattle/blob/5cb489f86809b923fb2d2fa3ad480b9d547190c9/rattle/compiler/backend/runtime_windows/asm/prestart.S).
Python recognizes exactly `48 8d 0d disp32` and `4c 8d 79 10` with a
nonnegative little-endian signed displacement. AnTT independently computes
the eleven expected bytes from the same displacement used by the address
equations. It requires equality with the supplied byte tuple. A regression
changes the last byte from 16 to 24 while leaving both address equations
alone and requires a type mismatch at the encoding declaration.

Assume the first LEA
computes the next instruction address plus that displacement in RCX,
and the second adds 16 to RCX to produce R15.

For any load base where the image fits, AnTT checks that these expressions
reach the two-word runtime area and the import address table respectively.
The table fits in the 64-bit address space. The eleven instruction bytes
are in text and survive import resolution in the model. There is no claim
that the processor executes them or that a particular address is mapped.

## Application manifest

The seed can emit four sections. The new linker appends a read-only
resource page after the imports. Both move by the same distance across
the zero-filled region. The image-specific resource claim checks the raw
file offset and loaded value of every byte in the resource page,
including the XML and padding. The PE checker requires the fixed manifest and rejects
unexpected entries, payloads and nonzero padding. Import references must
still stay within the import section. The broad replacement model allows
changes throughout the tail. For a loader that confines its writes to
.idata, `bound_resource` proves the same file correspondence after binding,
using the end of .idata computed independently of the start of .rsrc.
These assumptions do not establish how Windows interprets the XML.

## First call to TlsAlloc

The console profile also checks bytes 11 through 56 of the entry code
against the fixed stack setup and indirect CALL in
[prestart.S](https://github.com/anthropics/rattle/blob/5cb489f86809b923fb2d2fa3ad480b9d547190c9/rattle/compiler/backend/runtime_windows/asm/prestart.S#L27-L37).
The extractor requires one named kernel32.dll import of TlsAlloc. AnTT
checks the call's seven bytes against the fixed encoding for a displacement
of 160 and checks the named slot's RVA against the IAT plus 160. For
every allowed base, all eight bytes of that slot fit in the image and
read from offsets 176 through 183 of the replacement import section.
All 57 entry bytes survive the modeled loader writes.

Given a 16-byte aligned stack top with at least 13 blocks of 16 bytes
available below it, AnTT checks the arithmetic of the 64-byte thread
block, 128-byte reservation, return address and 32-byte home area.
The four zero stores fit below the aligned top. The model assumes the
instruction meanings, the stack mapping and the identification of
the import by Python. It does not prove that the replacement bytes
point to TlsAlloc, or model the function's result or the thread
environment block. The negative tests change a stack allocation,
redirect the CALL, exchange two imports in both tables, and rename
the imported function.

## Checking

Use an exported tree with regular files or a checkout with working symlinks.
Run from the repository root. Substitute the path of the trusted AnTT binary.
The model alone needs no experimental compiler.

```powershell
$env:MAPPING_ANTT = 'C:\checker\antt\target\debug\antt.exe'
& $env:MAPPING_ANTT check --no-cache tools/windows/mapping/src
python -m unittest discover -s tools/windows -p test_mapping.py -v
python tools/windows/check_mapping.py --antt $env:MAPPING_ANTT bank.exe rattle.exe
```

The tests use a synthetic, non-executable layout. The proof pair runs only
when MAPPING_ANTT is set. Changing the preferred base so that the image
would cross the address limit must fail in AnTT even when structural
checks pass. Flipping a low displacement bit must fail the generated
address equality even though both opcodes and the PE layout still match.

The optional last command reads local images without executing them.
It checks the expected PE profile, then generates decimal instances
for file size, import address table bounds, preferred entry address and
preservation of the entry cell. It creates a temporary project under
tools/windows, checks it without cache and prints the digest of each
input snapshot only on success.

## Trust boundary

Trust Python to extract the actual fields and bytes and check the PE
structure. Trust the instruction encoding specification, the AnTT kernel
and the native nat extension. The SHA-256 labels record inputs outside
the theorem. The model assumes the specified copying, zero fill and
confinement of import writes. It does not derive these facts from the
Windows loader. It does not cover runtime pointer fixups, instruction
semantics, actual DLL behavior, machine code correctness or MIR contracts.
Many instruction changes preserve all layout properties. No executable
verdict is produced.

## Outgoing x64 C calls

For the experimental MSVC fixture only, add `--ffi` to the image check.
Set `MAPPING_ABI_IMAGE` to one of the C or C++ fixture executables to run
the additional mutation test with `MAPPING_ANTT`. Use the same image as
the native test, without modifying it on disk.

The extractor matches the R12 target load, R13 source pointer, EBX slot
count and direct call in text. It follows the target thunk to an import
of calls.dll and checks the adapter's initial LEA and the digest of the
remaining 134 bytes against the pinned [assembly and generated bytes](https://github.com/anthropics/rattle/blob/5cb489f86809b923fb2d2fa3ad480b9d547190c9/rattle/compiler/backend/abi/ffi/targets/src/windows_code.rt).
The fixture expects six slots for mixed, six for transform including its
hidden result pointer, and four for invoke including unused home slots.

For each extracted count AnTT checks the expected size and proves the
[Windows x64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention)
stack arithmetic. Assume an aligned Windows stack top with space below
for the slots and the return address. The pre-call stack pointer stays
16-byte aligned. The first 32 bytes after the return address fit. Each
descending copy index addresses its own eight-byte slot without wrapping.
Slots after the first four start at offset 40 from the callee entry stack
pointer. The regression changes a six-slot immediate to four while keeping
the home area intact.

Trust the fixture signatures, byte-pattern recognition, adapter digest
and the interpretation of those instructions. Matching byte sequences
does not show reachability or rule out other calls. The result does not
cover the contents of slots, register assignment, actual stack availability,
TLS lookup, callbacks, nonvolatile registers or DLL behavior.

## Return from TlsAlloc

Add `--tls-result` to check images linked by the local port. Stage 1 is
linked by the external seed and receives the earlier checks only. The
new profile checks the next 24 bytes, through both stores, and the ten
bytes at the forward failure destination. These bytes survive modeled
import resolution. The failure branch leads past the stores to code
that requests exit status 1 via the first IAT slot and ends in UD2.
Python identifies that slot as kernel32.dll!ExitProcess.

Model the 32-bit self-move as reducing the return register modulo
2^32. For any two 32-bit halves, AnTT proves that only the lower half
remains. Given an index below 64, the saved index occupies the second
runtime word and the thread pointer fits in the modeled array of 64
eight-byte slots beginning at GS.base + 0x1480. Assume the GS mapping,
the meaning of the instructions and that the imported call preserves
the nonvolatile registers. The model does not establish those facts or
guarantee that the OS allocated a particular index.

## TLS store effects

The `--tls-result` profile also instantiates a state transition for
each image. Its inputs are the returned RAX, the preserved RBX, the
absolute IAT and GS addresses and a byte-addressed memory. Assume the
checked instructions have their x64 meanings and that writes succeed
without interference. The model treats register values as natural
numbers and uses the low eight bytes of RBX in little-endian order.

For an index below 64, the next instruction starts at entry + 81. Each
byte of the normalized index is stored in the eight bytes before the
IAT. The selected GS slot contains the bytes of RBX. The second write
preserves the first when the 64-slot area lies entirely before or after
the image. Under this separation assumption every image byte outside
the index word retains its value, including the text and resolved IAT.
The model also gives a frame property outside both writes.

For any other index, the modeled jump reaches the checked failure
destination without changing memory. This statement stops at entry
to the failure handler. It does not claim that an imported function
returns, that Windows maps the assumed addresses, or that the full
program satisfies a source contract.

The memory regression checks 19 expressions including the last slot,
an index with nonzero high bits, the first invalid index and the failure
sentinel. It also checks that changing the cutoff or reversing byte
order breaks the proofs or examples.

### Processor checks after TLS setup

Use `--cpu-start` for stages 2 and 3 and locally linked bank images.
It includes `--tls-result`. Starting at entry + 81 after the two stores,
the model takes the observed maximum basic CPUID leaf, leaf 1 ECX,
XCR0 low word (32 bits), leaf 7 subleaf 0 EBX and extended leaf
0x80000001 ECX. The basic maximum must be at least 7. The remaining
values must contain masks 0x38c01000, 6, 0x128 and 0x20 respectively.
Extra bits are allowed. A passing check reaches entry + 188 after the
RBX restore instruction. Each failed check branches to entry + 659.

For each image AnTT checks the instruction bytes, including the five
relative displacements, and the call sequences for SetErrorMode and
GetStdHandle. It checks the import slot positions and proves that the TLS
writes preserve those slots and the intervening startup text. Import names
come from the Python PE reader. As above, the decoder and instruction
meanings are trusted. Assume uninterrupted execution and that reached
queries return normally. The code does not check the maximum extended
leaf. These predicates describe the observations the routine tests.
They do not certify complete ISA support, prove register preservation,
or model execution inside the imports or the rest of the error handler.

### Main stack allocation

The same `--cpu-start` profile checks the call to VirtualAlloc at
entry + 219. It requires a null address, 64 MiB, reserve and commit
flags and read/write protection. It checks the import at IAT + 8,
the failure bytes at entry + 936 and the instructions through the
store ending at entry + 255. The TLS writes preserve the import and
these code bytes under the preceding separation assumption.

Use memory immediately after VirtualAlloc returns as the initial
state. A null return branches to the failure handler without a store.
For a nonzero result, assume a fresh allocation of the requested
size and a separate writable 128-byte Windows frame, both within the
64-bit address space. The string area begins 63 MiB above the result.
Its exclusive limit leaves 17,408 bytes above it. The model proves the
bounds, the eight little-endian bytes written at RSP + 88 and preservation
of all other bytes by this store. It stops before GetCommandLineW.
The imports, their side effects and register preservation are assumed.
The argument and environment copies still need separate proofs.

## Heap allocation flags

Pass `--heap rattle/compiler/backend/runtime_windows/src/blobs.rt` on the
exported tree. This includes the CPU profile and its VirtualAlloc slot
check. The checker locates the unique digest-pinned dispatch routine in
text. AnTT compares all 49 bytes at dispatch offset 564 with the expected
selector. It checks the preceding IAT setup and syscall comparison at
dispatch offset 175, the allocation result test at 613 and the error block
at 408. Loading and replacing imports preserve the first 1,594 bytes of
dispatch, including these blocks. For every base where the image fits,
the signed relative branches land at the expected addresses without
wrapping the instruction pointer.

Given entry to sys_mmap with a 64-bit length in RSI and flags in R10,
the model uses wrapping subtraction and an unsigned comparison. Exactly
flags 0x22 and lengths from 2,097,136 through 4,194,303 select 0x103000.
All other inputs select 0x3000.

The conditional control-flow model compares the low DWORD of the syscall
number with 9. At the allocation return it tests the full 64-bit pointer.
A null result branches to the sign-extended -ENOMEM immediate. A nonzero
result reaches the common restore block at 417 unchanged. If a page fits
at that address, it lies below the reserved error range. The proof stops
at the restore block. It assumes the frame setup, return from VirtualAlloc
to offset 613, the instruction meanings, the IAT base in R15 and the
import binding. It does not prove reachability,
allocation success, placement or WinUser support for MEM_TOP_DOWN.

### Whole-allocation release

The same option checks the syscall 11 gate at 188, the stack and allocation
branches at 627–746, the allocation query helper at 769–822 and the zero
return at 404. The PE reader requires kernel32.dll VirtualFree and
VirtualQuery at IAT offsets 16 and 24. Additional imports of the same
names elsewhere cannot satisfy those checks.

Assume a nonempty range with no overflow in base + length + 4095, the
saved stack pointer at frame offset 96 and ABI-preserving API calls.
A stack pointer in the half-open range selects deferred release. Otherwise
the model tests allocation owners at the base, the last requested byte
and the next page boundary at or after the end. A failed query or a
MEM_FREE response gives owner zero. Other successful queries supply the
AllocationBase field. When the first two owners equal the base and the
third differs, control reaches VirtualFree(base, 0, MEM_RELEASE).
A nonzero low DWORD selects the zero return. An owner mismatch or a zero
result reaches the fallback at 747.

These claims assume x64 instruction semantics, valid query buffers,
the loader bindings and the reported query results. The whole-release decision ends at the fallback entry. The model assumes Windows API semantics and no concurrent changes.

### Partial release across regions

The fallback at 747 sets EBX to zero. The advice path at 823 sets EBX
to one for MADV_DONTNEED. Both call the helper at 856. The model checks
the linked instructions through its return at 998. For an active cursor,
assume VirtualQuery returns a region containing the cursor and that its
end and the request end fit in a 64-bit address. The helper clips the
region end to the request end. AnTT proves each such step has positive
length, fits both bounds and strictly decreases the remaining byte count.

Only MEM_COMMIT selects VirtualFree with MEM_DECOMMIT. The advice path
also requests recommit with read/write protection. A failed query stops
the walk. A null VirtualAlloc result sets BL to two. EBX began at
one and the Windows ABI preserves it. The helper keeps the marker
across subsequent regions, so the caller branches to the negative
ENOMEM return at 408 even after a later successful recommit. The
model checks the syscall 28 comparison, the VirtualAlloc import at
offset 8 and the linked code for this transition. It assumes control
reaches these instructions and Windows follows its API contracts.
VirtualFree failure and a failed query still have no separate error
return. The Windows test uses a private import table to fail only the
first of two recommits and verifies both the return and page states.
Progress through the region list does not establish that either operation
succeeded. The proof assumes the x64 instruction semantics and ABI,
including preservation of the cursor and limit across calls.

The native decommit.rt fixture sets the second page read-only, then
unmaps a prefix spanning three protection regions. The 3-page prefix
uses the direct path. The 64-page prefix reaches the discard threshold.
For both sizes it checks the reservation and state of each requested
page and the protection of the remaining committed page before releasing
the entire reservation. This samples observable results in three compiler
modes. It does not trace intermediate calls or establish a general
VirtualQuery contract.

### Deferred stack release

The child starts with zeroed pending words in the 64-byte block W on its
Windows stack. During dispatch, the TLS slot supplies W and the function
reserves a 448-byte frame below it. When sys_munmap defers a release, the
model checks that the address and length occupy W and W+8 in little-endian
order and that no other bytes change in those two stores. The saved exit
status and the query buffer are below W.

The checker binds the switch, child initialization, syscall 60 comparison
and thread exit blocks to the linked dispatch. A zero pending address skips
VirtualFree. Otherwise a nonzero low DWORD selects the exit block. A zero
result selects the decommit fallback. The final call loads the saved exit
code and uses kernel32.dll ExitThread at IAT offset 40. The proof assumes
a valid TLS slot and stack, ABI-preserving calls and an unchanged pending
record between dispatches. It does not prove the lifetime of the thread,
reachability of each block, or the semantics of ExitThread.

The stack_exit.rt fixture requests a 5 MiB worker stack to avoid the two
default-size reuse slots. It queries the worker's local array and its
allocation base. The parent joins, waits for the Windows thread handle
to signal, closes the handle and checks for MEM_FREE at the former array
address without dereferencing it. This is a point observation. Address
reuse before the query could cause a failure. It cannot identify the
specific release path taken.

## Direct import and stack argument audit

The optional WinUser experiment checks the 60 direct import slots of
stage 2, stage 3 and the three bank images. It uses the
[Foundation WinUser AnTT model](https://github.com/rattle-foundation/rattle/tree/b52d69f191cae5dabf7f7cc0ac8ca53b01fb5021/win-model/win-user)
by Open Rattle contributors (Apache-2.0). Fetch the fixed revision once
from the project root. The checker reads its pinned Git tree without
checking out the other project. It uses our AnTT library and the nat
extension. Subsequent runs work offline.

```powershell
$ErrorActionPreference = "Stop"
$PSNativeCommandUseErrorActionPreference = $true
git fetch --no-tags --depth=1 https://github.com/rattle-foundation/rattle.git b52d69f191cae5dabf7f7cc0ac8ca53b01fb5021
$out = 'D:\rt\rattle\build\windows-native'
$env:WINUSER_ANTT = 'D:/rt/antt/target/debug/antt.exe'
$env:WINUSER_IMAGE = "$out\bank-3-dev.exe"
python -B -m unittest discover -s D:/rt/tools/windows -p test_winuser.py -v
python -B D:/rt/tools/windows/winuser.py --native-stack --native-heap --antt $env:WINUSER_ANTT "$out\stage2.exe" "$out\stage3.exe" "$out\bank-3-dev.exe" "$out\bank-3-baseline.exe" "$out\bank-3-O3.exe"
```

Python checks each image against the pinned runtime import order, the
entry instructions loading the IAT base and the stack allocation block
at offset 200. AnTT checks one shared set of claims for those identical
facts. It checks DLL identities for 39 functions and accepts the startup
VirtualAlloc arguments. Two negative examples change the allocation flag
to 0x103000 or 0x1000. The current model rejects both. Heap placement and
commit-only requests need separate semantics.

With `--native-stack`, the Windows checker makes one
[VirtualAlloc](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualalloc)
call using the common request and releases the returned base with
[VirtualFree](https://learn.microsoft.com/en-us/windows/win32/api/memoryapi/nf-memoryapi-virtualfree).
Either failure stops the check. In a temporary copy of WinUser.Tests,
AnTT replays both observed results from the model's initial state. Four
synthetic traces check misalignment, overlapping allocations, a successful
interior release and a second release. Only the original pair of calls
runs on Windows. The address comes from the Python process. This probe
does not observe the stack of a running Rattle program.

With `--native-heap`, the original model must pass first, including both
flag refusals. The checker then uses a second temporary copy with one
TOS change to the VirtualAlloc row. It permits 0x103000 for a null
address and read/write protection with the same allocation effects as
0x3000. Commit-only requests remain excluded. This AnTT extension assumes
the same lifetime rules for top-down allocations. It does not model the
address search order or change the Foundation Lean model.

The workflow runs `check_mapping.py --heap` first. AnTT checks the five
requests in `heap_cases.py` against the linked selector model, covering
both boundaries, their neighbors and a stack flag. The Python process
allocates and frees each request independently. For each observed pair,
the extended checker also rejects synthetic misalignment, overlap at a
distinct aligned address, interior release and double release. These
probes do not trace the Rattle process or establish allocation success
for other inputs.

The same optional workflow then builds `heap_api.rt` with stage 3 in
Dev, Baseline and O3. Each Rattle process calls VirtualAlloc and VirtualFree
directly for those five size and flag pairs. Only this fixture permits two
additional kernel32.dll imports at IAT offsets 512 and 520. The harness
checks the ordered requests, reads the actual base and release result and
replays them in a fresh extended project per executable. Addresses may be
reused across probes because each mapping is released before the next call.
This checks the explicit API calls reported by the fixture. It assumes the
fixture and compiler faithfully report them. It cannot establish the calls
made internally by map_pages or prove that the executable implements MIR.

A successful audit still lists 21 gaps, including TlsAlloc. DLL identity
alone says nothing about the arguments of the other functions. Dynamic
resolution, extra DLLs, execution of the startup path and conformance of
Windows to the model remain outside these checks. Keep the PE mapping
checks and the Linux executable theorem separate.

### Experimental x64 unwind table

With the pinned LLVM package on PATH and STREAM_PAIR_CC set as in
prepare-x64.ps1, run `python -B -m unittest discover -s tools/windows -p test_unwind.py -v`.
This reproduces the runtime link with asynchronous unwind tables for emu.c
and frame annotations for allocation_of and window_procedure_entry.
The compiler export takes the new dispatch bytes and frame data from
the same two-section link. The external seed can still generate older
four- or five-section images. Compiler stages two and three, their bank
samples and packaged images require the seven-section layout.

The test binds the exception directory, the linked code and all its
descriptors to one digest. Enabling unwind information can change branch
distances even when all prologues match. After a runtime change, inspect
the new link and update the pair digest and expected coverage together.
The table uses relative addresses and shares identical descriptors as
in [OpenRattle frames.rt](https://github.com/openrattleorg/rattle/blob/c13226148c/rattle/compiler/backend/windows/src/frames.rt#L162-L192).

On Windows the test supplies the rebased table to
[RtlVirtualUnwind](https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtlvirtualunwind)
using a synthetic stack at entry and after each prologue operation.
It checks the caller's instruction and stack pointers and saved registers.
The sampled code stays in a read-only array.

The linker writes read-only .pdata and .xdata sections after .rsrc.
The exception directory covers just the sorted rows. Each section fits
in one 4 KiB page. The checker verifies the exact ranges, descriptors,
padding and associated dispatch bytes. AnTT checks byte preservation
for both sections when import writes stop at the end of .idata.
The frame_lookup.rt fixture calls
[RtlLookupFunctionEntry](https://learn.microsoft.com/en-us/windows/win32/api/winnt/nf-winnt-rtllookupfunctionentry)
at the first and last instruction bytes of each range in the loaded
Rattle image. These checks cover 45 C routines and two assembly helpers. The stack switch, child thread entry,
decommit, startup and generated Rattle frames still need separate models.

### Conditional WinCall entry

The bootstrap workflow's WinUser option checks the same exit request against
[Foundation WinCall](https://github.com/rattle-foundation/rattle/tree/7648dfaa94fc51c85e10a10ff0ff0ef341d45c69/win-model/win-call).
The workflow checks out the model sources and verifies their normalized digest
before mounting them. Both WinCall and the observed exit replay use the same
WinUser module. No Windows API is invoked by the proof checker.

For a local check of the entry conditions without observed exit replay, run this from the exported
rattle directory after generating the three return fixtures. Set
`$foundation` to a checkout at the revision above.

```powershell
$check = '../tools/windows/check_mapping.py'
$common = @('--antt', '../antt/target/debug/antt.exe',
            '--heap', 'compiler/backend/runtime_windows/src/blobs.rt',
            '--win-call', $foundation)
$dir = 'build/proof-host/return-sample'
python -B $check @common --return-sample "$dir/dev.exe" "$dir/O3.exe"
python -B $check @common --baseline-return "$dir/baseline.exe"
```

[ExitBridge](ExitBridge.antt) uses the linked dispatcher's table address,
pseudo-handle, exit status and CALL stack write. Given a matching WinCall
moment, it proves Starts for TerminateProcess at slot 54 and the exact return
address. The two eight-byte views are the resolved import pointer and the
pushed return address. The proof assumes the named import, matching registers
and views, control state, stack permissions and absence of interference.
It does not derive those premises from Windows loading or prove the entire
execution. Three negative checks change the table offset, status and return
address separately.

### WinLoad and the return fixtures

The same `--win-call` checks also mount [WinLoad](https://github.com/rattle-foundation/rattle/tree/7648dfaa94fc51c85e10a10ff0ff0ef341d45c69/win-model/win-load/antt/WinLoad).
Its `Parse.fixed` requires a PE signature at file offset 128. Our compiler
writes it at 64. [The existing PE reader](../pe.py) validates the linked
image. [win_load.py](../win_load.py) projects its seven sections, entry,
stack sizes, image size, import table and named slots into WinLoad records.
DLL names are normalized to lower case. AnTT checks that no section is
both writable and executable, that every imported pointer fits in the
table and that the exit slot is at the dispatcher's expected offset.

Given WinLoad's Documented and Assumed conditions for this image,
[LoadBridge](LoadBridge.antt) and the generated loadEntry establish the
entry address, the image bound, the file bytes and RX permissions across
the code section, and the little-endian target of TerminateProcess.
The generated loadedRequest supplies the image bound and both memory
premises to exitRequest, using one process for the code and import slot.
It relates the target used by the WinCall entry condition to that process's
resolved function. The tests also reject writable code and a target shifted
by one byte.

This is conditional on the PE reader, the projected fields and the file
byte premises. It assumes startup kept the code and the eight exit slot
bytes intact up to the fixture call. It does not verify the PE parser,
derive those startup invariants, or establish that Windows satisfies
the model for every input.

### Startup stores before argument conversion

For the same WinLoad fixtures, [Startup.antt](Startup.antt) models the
successful path through entry + 255 in [prestart.S](../runtime/prestart.S).
It applies four zero stores, pushes the return addresses of TlsAlloc,
SetErrorMode and VirtualAlloc, applies the two TLS stores and writes the
string limit at RSP + 88. The checked prefix and CPU blocks specify the
instructions. The effects are modeled explicitly, without an x64 decoder.

The lowest CALL write starts 200 bytes below the aligned top. Alignment
can discard 15 bytes. Given 215 bytes of free committed stack on entry,
WinLoad's stack bounds and separation imply that all eight stack writes
stay within it and miss the image. The TLS index write changes eight
bytes just before the IAT. The selected GS slot must be disjoint from
the Windows stack and the image. Imported calls must preserve the image,
and the last two must also preserve that slot. The model assumes a
successful CPU check and allocation and the specified register inputs.

The generated startedRequest proves that the two TLS words survive to
this point and carries the loaded code and exit slot into the exit proof.
Preservation from here through argument conversion and runtime startup
to main remains a premise, as do the later TLS and WinCall conditions.
The optional suite rejects reducing the entry guarantee to 214 bytes or
moving the fourth zero store to the aligned top.

### Argument and environment layout

With the same optional fixtures, [Arguments.antt](Arguments.antt) checks
the sizing calculations in prepare_strings and strings_ready. The
initial 64 MiB allocation suffices for up to 131067 arguments and
environment entries combined and 983040 measured bytes. Either limit
can independently force replacement. Both paths reserve five extra
pointer slots, align the table to 16 bytes and leave at least 62 MiB
below it. The string region fits the measurement plus the extra empty
path byte when argc is zero, excluding the final 17408 bytes.

The arithmetic assumes nonnegative argc below 2^31, envc below 2^47
and measured bytes below 2^50. Placement requires a 16-byte aligned
allocation within the x64 address space. An eight-byte table store
preserves any byte outside the allocation.

[argument_layout.py](../argument_layout.py) compares entry offsets
353–386 and 1042–1197 with the linked bytes, checks the allocation
imports and uses WinLoad to show the same file offsets are readable
unchanged before GetCommandLineW. The checks assume a matching input
file and successful allocation. They do not prove instruction execution,
the measured lengths, API effects or actual string writes. Mutation
tests change the rounding constants for strings and pointers separately.

### Counting and writing one argument

[Encoding.antt](Encoding.antt) models a NUL-terminated string as a list
of nonzero code points after UTF-16 decoding. It proves that combining a
high and low surrogate produces a four-byte code point, and that an
isolated surrogate takes three bytes. Both passes use the width thresholds
128, 2048 and 65536. The measured count includes the terminator.

For any list, the guarded cursor reaches the measured end if enough
space remains and returns zero otherwise. On success, a separate memory
model writes each character's interval and a final zero. For arbitrary
payload bytes it preserves every byte before the destination and every
byte from the measured end onward. Given the placement assumptions and
a prefix plus current measurement within the budget, argConversion
proves capacity and preservation below the string region and at or above
its limit, including the pointer table and disjoint image and TLS cells.

The optional WinCall checks also cover entry offsets 1331–1536, from
measure through the encoder's prefix table. The proof does not derive
the decoded list from Windows memory, specify the nonzero payload bytes,
or model scratch writes. The vector proof below supplies the budget.
Instruction execution and stability of inputs between passes remain open.

### Full argument and environment vectors

[Vector.antt](Vector.antt) takes the same two lists of decoded strings
for both passes. The first pass measures arguments, a second copy of
the first argument when present, then the environment. The second pass
writes arguments, environment and finally the path. With no arguments
the empty path needs one extra byte. The cumulative bound supplies room
for each encode call without a separate size premise per string.

The allocation model interleaves pointer and string writes. It includes
argc, the argv separator, the environment terminator and two auxiliary
vector zeros. The path consumes no extra pointer slot in this block.
Given the placement assumptions, argVector proves the guards succeed
and the writes preserve bytes below the table and from the string limit
onward. argVectorKeeps applies this to a disjoint image and TLS slot.
argStackLimit checks the rounding and subtraction used for RLIMIT_STACK,
including space for the final 8192 bytes above the rounded top.

Linked checks now include offsets 387–607 and 946–1041. The tests redirect
the path conversion and environment measurement calls, and separately
drop the repeated path from the modeled count. The model still assumes
stable decoded input and counts in the range of argArithmetic. It omits
the Windows scratch pointer, helper call frames, the separate stack-limit
store and the effects of external APIs. It does not interpret the x64
instructions or establish the nonzero payload values.

### UTF-16 input spans

[Utf16.antt](Utf16.antt) supplies decoded lists to the vector model.
It adapts the [core decoder](../../../rattle/library/core/specs/Text/Utf16.antt)
by keeping the raw value of an unmatched surrogate. A high surrogate
consumes the next unit only for a matching low half. A regression
combines two consecutive high halves, the maximum pair, an isolated low
half and a trailing high half.

Each input span specifies bytes in a memory snapshot, nonzero UTF-16
units, a final zero word and a representable exclusive end. The proof
checks the little-endian reads, including the final possible lookahead.
It relates the high block to rounding down by 1024 and the low block
to the 32-bit unsigned difference used by the encoder. The linked
comparison uses the decoder's constants for both surrogate thresholds.

argFromMemory combines the reads with preservation of disjoint image
and TLS cells. argReadAfterFill proves the same decoding remains valid
after the modeled allocation writes for any disjoint source span.
These claims assume the API-supplied span lists and a stable snapshot.
They do not derive the lists from Windows pointers, guarantee stability
across external calls or interpret the x64 loads, mask and branches.

### Output bytes for one input span

[Payload.antt](Payload.antt) adapts the byte equations from the
[core UTF-8 specification](../../../rattle/library/core/specs/Text/Utf8.antt).
For Unicode scalars these are UTF-8. A lone surrogate uses the same
three-byte calculation to preserve Windows filenames. Such a sequence
is outside the scalar UTF-8 specification.

The model expands the continuation loop for each possible width.
It checks six-bit masks and prefix ORs with native.Bits, and relates
repeated division by 64 to the shifts in the byte equations. The three
multi-byte marks come from the same definitions as the linked table
check. The high-surrogate mask is related to the block test in Utf16.antt.

argSpanEncoding uses the source span and capacity premises to prove the
read trace, final cursor and each expected byte in the single-string
write model, including the trailing NUL. This specializes the payload
function left arbitrary in the separation proofs. The loop still needs to be derived from x64 execution. The table proof
below checks the final contents of the full allocation model. Mutation tests change the continuation mask equation, the byte
index and the linked four-byte prefix.

### Final startup table

[Table.antt](Table.antt) checks the final memory of argFill, including
stores that follow the first argument. argBatchContents reads each
eight-byte pointer in little-endian order and verifies the destination
fits in 64 bits. At that destination it checks every encoded byte and
terminator. The proof tracks the pointer and string regions separately
so later writes may modify the gap between them.

argTableFromSpans applies the result to both allocation paths and both
decoded input lists. It includes argc, the argv separator, the environment
terminator, the two zero words of the auxiliary vector and the trailing
copy of the program path. With no arguments the path is a single NUL.
The negative controls shift every pointer by one byte, increment argc
and set the last auxiliary word to one.

These are postconditions of the memory model. The input spans, allocation
and CPU assumptions still apply. The proof does not establish that the
actual machine executes these stores or that later runtime code preserves
the table through entry to main.

### Startup MOV instructions

The optional WinCall suite projects six table stores at entry offsets
392, 425, 484, 487, 491 and 570. [StoreStep.antt](StoreStep.antt) decodes
the register stores from RAX and R13 through RDI with displacements
0, 8 or 16 as used by these sites. They use the pinned assembler Store,
execute and destination definitions. The assembler lacks an immediate
store constructor. For the exact C7 form with a zero immediate the
decoder uses set_bytes directly and falls through by seven bytes.

For each site the checker requires the linked bytes to decode to the
expected length and operation. It also derives that decoding from the
projected instruction memory under the WinLoad assumptions, matching
source bytes and preservation of the instruction until its fetch.
[StoreBridge.antt](StoreBridge.antt) equates the resulting bytes at
every address with the table model's put8. The registers are unchanged
and the next address is the instruction end.

The proof assumes room for the eight-byte write without address wrap.
It does not derive write permissions, the incoming register values or
the execution path to each store. The model omits faults and concurrency.
Mutations affect the source register, zero immediate and displacement.

At offsets 484, 487 and 491 the checker also composes the three MOVs.
It assumes RAX is zero, 24 bytes fit at RDI and that range is disjoint
from the eleven instruction bytes. Only the initial code span must match
the loaded bytes. Each later instruction is decoded from the state left
by the preceding store. The trace checks fallthrough to offset 495,
unchanged registers, three zero slots and preservation of every other
byte. The trace takes RDI as an input.
The overlap and address-wrap tests weaken the respective bounds by one.

The linked claim at offset 482 discharges the zero-register premise
of the three-store trace. It checks the exact 31 C0 bytes, applies
32-bit XOR to the low 32 bits of RAX and zero-extends the result with
the projected set_register. The native.Bits bit_xor_self theorem gives
zero for arbitrary initial RAX. RDI and the remaining instruction bytes
are preserved. As with the MOVs, this is a register and memory model.
It does not track flags or prove that control reaches the XOR. Changing
the opcode to OR or the source to ECX must fail the linked decode.

The placed trace connects these four instructions to both allocation
paths. It assumes that the argument allocation succeeded, is aligned,
fits in the address space, is writable and does not intersect the image.
The permission map belongs to the post-allocation state. The theorem
bounds all 24 destination bytes and derives their writability and
separation from the code. It uses an eight-byte cursor advance for each
converted argument and environment string, plus argc and the separator.

At offset 482 the actual RDI must agree with that cursor, the code must
be preserved and the initialized pointer and string ranges must match
the prefix model. No initial values are required for the tail, padding
or path buffer. The final table theorem uses the memory produced by
the MOVs followed by the modeled path write. It does not execute the
conversion loops or establish the Windows allocation contract.

At entry offsets 392 (argc), 425 (separator) and 570 (convert) the
paired claims decode the store and fetch the following ADD RDI,8 from
the updated memory. Each claim requires that the store miss the four
ADD bytes and that the next pointer fit strictly below 2^64. A final
eight-byte store ending at 2^64 could fit even though advancing the
register would wrap. Only 48 83 C7 08 is accepted. The register model
uses the wrapped sum from add_with with no carry and omits flags.

The placed trace uses this same wrapped update once per list entry and
once each for argc and the separator. The allocation bound proves that
the resulting cursor agrees with the natural-number table layout.
Reaching the sites in this order and preserving RDI between pairs remain
loop assumptions. The model checks the pair in convert before the call
to encode. It does not model the return from that call.

### Conversion return paths

At entry + 590 the linked claim checks the 18-byte suffix of convert
in both the file and the instruction memory after encode. The projected
TEST and JZ use only the zero condition. If the string fits, including
its terminating byte, the measured count is positive. ADD advances R13
by that count. The projected assembler RET reads the saved address and
restores RSP. This path requires a saved target in user space.

If any width check fails, including the final terminator, the capacity
model returns zero. The failure path advances RSP by eight without
reading the return address. The signed jump from entry + 608 lands at
start_failed (entry + 1198). Both paths preserve RDI and the memory
present at entry + 590. Earlier partial encoder writes are not undone.

This is a fixed-sequence model. The claim assumes control reaches the
suffix, R13 holds the destination, RAX matches the capacity model's
count, the stack increment fits and the code bytes are preserved.
It does not execute the encoder loop, establish stack access permissions,
prove other flags or model the subsequent diagnostic calls.

### Count and memory in encoder write mode

[EncodeLoop.antt](EncodeLoop.antt) models the write-mode loop over
decoded UTF-16 points. Its count starts at zero independently of the
destination. Both cursor and count use the assembler's 64-bit wrap.
The limit leaves room to compute a candidate address for four bytes.
Each capacity check precedes a character write, including the final NUL.

With sufficient space the loop produces the measured byte count and
the complete byte image from argWrite. On overflow it returns zero and
retains the completed prefix. In either case it preserves bytes outside
the output range. Concrete checks exercise an exact fit, a missing NUL
slot and an incomplete second character after an isolated surrogate.

The linked argLoop claim takes a terminated UTF-16 span, a nonzero
destination at or below the limit and a projected caller state. It
computes the post-call RAX and output memory, then uses the convert
suffix proof. It requires that the output range miss the input span,
saved return address and suffix code. A successful RET still requires a
valid saved user address. This summary abstracts the inner instructions,
scratch stack and volatile registers of encode. The correspondence of
the linked encoder loop to the summary remains to be proved.

### Linked width, count and capacity instructions

[WidthStep.antt](WidthStep.antt) checks the 56 bytes at entry + 1414
through the unsigned capacity branch. The fixed instruction sequence starts
R10D at one. Three unsigned comparisons against 128, 2048 and 65536
can each skip the remaining increments. The proof reads the immediates
and jump displacements from the sequence and shows that all paths reach
the ADD at offset 39 with the expected width. With room for four bytes
the addition produces the exact new count.

The generated argWidth step uses WinLoad and assumes the bytes still
match the pre-argument state when encoding starts. If the destination
range misses the sequence, every completed character write preserves
the next fetch. The trace includes the first failing capacity check's
width calculation or, when reached, the terminating NUL's width.

The TEST and JZ projection takes a zero destination to offset 107,
skipping the write in count-only mode. In write mode the trace projects
LEA, CMP and JA. A candidate pointer equal to the limit reaches the
write block at offset 56. A pointer above the limit branches to offset
116. All offsets here are relative to the start of the width block.
The write-mode trace uses decoded points and modeled writes. It does
not execute the code at the branch targets, prove decoding, or account
for the payload instructions and scratch stack effects.

### Encoder back edge and return sites

The 12 bytes starting at entry + 1521 contain TEST EDX,EDX, a backward
JNZ, the normal RET and the failure sequence XOR EAX,EAX and RET.
The argEnd claim checks those bytes in the memory produced by encodeLoop.
The initial bytes must match the loaded image and the output range must
miss the sequence. The preservation proof covers partial writes too.

For this fixed sequence, interpreting the negative rel32 gives entry
+ 1347, the next UTF-16 read. Both a nonzero decoded point in count
mode and its leading payload byte in write mode take that branch.
A zero EDX reaches the RET at entry + 1529. The failure path at entry
+ 1530 clears the entire count through the 32-bit register write.
The projection assumes the indicated EDX inputs. It does not establish
the intervening payload instructions or scratch stack effects.

### Returning from encode to convert

The argEnd claim starts immediately before the CALL in convert. It
checks E8 F3 02 00 00 at entry + 585 against the loaded bytes. The
projected relative CALL adds 755 to entry + 590 to reach entry + 1345.
It writes the address of the next instruction, entry + 590, into the
eight bytes below RSP. Reading that slot recovers the saved address.
The outer slot at the original RSP remains unchanged.

Both slots must be disjoint from the output range. The stack must
have room for the push and both pops without wrapping. The new slot
must also miss the encoder return sequence so that the CALL preserves
those bytes before the modeled writes begin.

The model selects entry + 1529 on a fit and entry + 1532 on overflow.
It checks the selected RET byte in memory after the modeled writes,
executes the projected RET and proves that RSP advances by eight while
the count, R13, RDI and memory are preserved. The second saved address
still has its initial value. The resulting state feeds convertOutcome.
Success requires a user address in the second slot. Failure discards it.

This composition uses the measured size to select the return site.
It assumes the register setup before CALL and the write-mode loop
summary with temporary writes described below. Stack access permissions
and individual instruction effects remain separate.

### Temporary width slot and descending byte stores

[EncoderScratch.antt](EncoderScratch.antt) projects one character
after a successful capacity check. PUSH R10 saves the width below the
encoder's incoming RSP. The continuation bytes are placed from the
last index down to one. POP R10 recovers the width and restores RSP.
A final store places the leading byte at index zero. Width one also
covers the terminating NUL, with no continuation stores.

The generated argScratch claim checks the 51 instruction bytes at
entry + 1470 and the four prefix bytes at entry + 1533 in the resulting
memory. The output and stack slot must be disjoint and both must miss
the checked code and table. Outside those two write ranges the memory
is unchanged. The eight bytes left by PUSH remain in memory after POP.

The linked single-character projection uses the instruction fields
described below. Stack and output access permissions remain assumptions.

### Scratch writes across the loop

[ScratchLoop.antt](ScratchLoop.antt) threads the memory from each
successful character through the rest of the write-mode loop. A failed
guard leaves memory alone and returns zero. Each completed character,
including the NUL, overwrites the temporary eight-byte slot.

For every address outside the slot the proof compares the final byte
with encodeLoop. It also proves equality of the two counts. The
induction allows the initial memories to differ at other addresses.
The examples check an empty string, a three-byte character with and
without space for its NUL, and failure before the first write.

The linked argEnd claim now uses scratchState for both RET sites and
the state entering convert. Before CALL it requires room for two
pushes. The output must miss the scratch slot and both saved addresses.
The return sequence must miss the two pushed slots. These bounds
protect the instruction bytes and both return addresses on success
and on partial writes. The loop starts with decoded points and uses
the fixed instruction template for nonzero characters.

### Byte arithmetic from the linked encoder

[EncoderBits.antt](EncoderBits.antt) projects the fixed sequence
checked by argScratch. For each continuation byte it reads the mask
and tag immediates at offsets 17 and 21, acts on the low eight bits of
EDX and shifts EDX by the low five bits of the immediate at offset 28.
The leading byte uses the table addressed relative to the end of LEA
at offset 40. The projection places the four prefix bytes immediately
after the 51 instruction bytes, omitting 12 intervening image bytes.

The proof covers every value below 0x110000, including lone surrogate
values. It equates the projected list with argExpected. The linked
claim uses bytes fetched before writing and checks their preservation
after writing. The loop uses the fixed template and proves agreement
with argPayload. Its terminating NUL still uses the explicit zero case.
This projection does not model a general instruction decoder or derive
the decoded input from execution of the UTF-16 reader.

### UTF-16 reader and surrogate lookahead

[EncoderRead.antt](EncoderRead.antt) checks the 67 bytes starting at
entry + 1347. The fixed MOVZX, AND and CMP projection uses the loaded
immediates to recognize a high surrogate. Only that path needs a second
word. The unsigned 32-bit difference from 0xdc00 selects a low half
when it is at most 1023. The SHL and LEA projection then combines the
two halves. Both short branches and the pair path meet at entry + 1414.

The generated argReader claim takes a stable terminated ArgSpan.
For its decoded list the projected EDX values agree with argDecode.
RCX advances four bytes for a pair and two for a lone unit. A failed
lookahead leaves the next word available. At the terminator the proof
allows any unused lookahead value and requires only the final two bytes.

[LiveReader.antt](LiveReader.antt) uses this snapshot proof as a
reference. At each reachable character it fetches the reader instructions
and the input words from memory after previous writes, including the
temporary width slot. A successful guard passes that new memory to the
next step. The failed guard returns zero with the current memory, including
any completed prefix. It imposes no further read on that path.

The generated claim starts before the projected CALL. Both the input
span and the reader block must miss the output range, the pushed return
address and the temporary width slot. Under these conditions the CALL
preserves the input and code. The live trace and the return proof use
the same decoded points and post-CALL state. The caller supplies the terminated input span.

### Encoder input registers

At entry + 577 the linked reader claim checks the two
MOV instructions and the relative CALL. The projected machine copies
R13 into R8 and loads R9 from eight bytes at RSP + 96. This displacement
includes the return address of convert and the frame's 88-byte offset
for the limit. The eight-byte read must fit without address wrap.

The projection preserves RCX across both moves and the CALL. The live
reader uses RCX, R8 and R9 from the resulting state. The limit word
comes from the caller's RSP + 88. The environment save begins just
above the word, and the CALL pushes below the old stack pointer.
When the pointer store also misses all eight bytes, the word survives
and the new RSP + 96 addresses the original slot. OS access permissions
and the value initially written to that slot remain caller obligations.

### Calling convert

The three paths start after the branch selecting an argument, an
environment entry or a nonempty argument table for the program path.
The argument path loads the pointer at R14 + 8 * RSI. The path copy
loads the first pointer at R14 and uses RSP + 112 as scratch space.
The environment path saves the current RCX at RSP + 96. This model
starts with that cursor after the caller selects an environment entry.

For each selection the projected CALL reaches entry + 570, decreases
RSP by eight and preserves R13. The store of R13 and advance of RDI
leave RCX equal to the selected pointer. The reader requires a valid
span at that pointer after the store. The indexed load uses the same
eight-byte load and register update as the machine projection because
its address type has no scaled index.

The linked claim compares 39 bytes across the three sites and the
first two instructions of convert. The caller supplies the initial
code bytes in the half-open range [entry + 411, entry + 1414).
When that interval misses the environment save slot, outer return
address and table write, inputKeeps proves that each stage preserves
those bytes. The linked claim uses the resulting memory for each
subsequent fetch. The argument and path selection guards remain external inputs.

### Environment cursor on successful conversion

[EnvScan.antt](EnvScan.antt) checks that the pointer table write
misses the outer return address and saved cursor. It derives the
return to entry + 461 when all output bytes including the terminator
fit. The encoder's output, scratch and stack writes must preserve
the cursor, the input span and the instructions they will access.
The linked claim reads the 21 bytes of MOV, ADD, CMP, JNE, DEC and JMP
from the resulting memory. MOV reloads RCX from the restored RSP + 96.

The scan advances by two bytes per UTF-16 code unit. It tests the
word at the previous address and returns to entry + 466 for a
nonzero word. The terminating zero leaves RCX at the exclusive end
of the input and reaches entry + 477. This also covers an empty
entry and surrogate pairs. A short output takes the existing failure
path and has no successful scan obligation. The initial environment
pointer, count and OS access rights are still external inputs.

The independent argGate claim checks the five bytes at entry + 446.
A zero count skips to entry + 482 without requiring a readable string.
For a positive count, the linked conversion preserves RSI. After the
scan, DEC reduces the count by one and JMP returns to entry + 446.
The proof checks the gate bytes again after the writes. A count of one
exits on this next test. A larger count selects the next entry.
This proves one iteration given a valid span. It does not establish
that all remaining entries have valid spans.

### Loading the environment frame

The argBegin claim starts at entry + 425 before the argv separator
store. The eight-byte store must miss the next instructions and both
frame words. The claim reads the remaining instructions from the
post-store memory, proves that RDI advances by eight without wrapping,
and binds RCX and RSI to the original words at RSP + 72 and RSP + 80.
The loaded count selects the exit or conversion branch of argGate.
This step assumes the frame already contains the two words.

### Counting the environment block

[EnvCount.antt](EnvCount.antt) starts with RAX immediately after
GetEnvironmentStringsW. It checks the linked 48 bytes from entry + 305
through the jump to prepare_strings. The pointer store precedes the
zeroing of ECX and the null test. Null branches to entry + 1198
without a readability premise. A non-null pointer to an empty block
reaches the count store with zero entries.

The successful path takes a contiguous list of nonempty ArgSpan
values in memory after the pointer store and a final zero word. It
requires the number of entries to fit in 64 bits. The count pass and
the conversion pass use the same UTF-16 scan proof with distinct
branch targets. The trace increments once per string, even when a
string contains multiple units or surrogate pairs. It ends at the
extra zero with the number of decoded strings and stores that count
at RSP + 80 without changing the pointer at RSP + 72.

The handoff to argBegin assumes that intervening measurement, stack
allocation and argv conversion restore RSP and preserve those sixteen
bytes. Under this condition and separation of the argv terminator,
RCX recovers the API pointer and RSI selects the first gate using
the proven count. The API contract, preservation by the intervening
code and validity of the block after conversion writes remain open.

### Measurement writes between counting and conversion

[MeasureFrame.antt](MeasureFrame.antt) projects the memory effects
of the measurement pass. It starts with the zero store to RSP + 104,
visits each argument, measures argv[0] a second time if present, then
visits each environment entry. Each environment call saves a cursor at
RSP + 96. Its value is arbitrary for this preservation proof.

Each measure call leaves two return slots below RSP. The outer return
offset is 976, 996 or 1021. The inner return offset is 1339. The model
reads both addresses back, adds the measured size at the callee's
RSP + 112, and proves that all sixteen bytes of the environment pointer
and count survive. With a representable total, the final word equals
argBudget. The measuredHandoff claim consequently only requires
preservation from the measured state through allocation and conversion.

The count-only accumulator uses the projected width instructions
at each character. With R8 zero the guard branches over the stores
regardless of R9. Nonzero points return to the reader. The final zero
adds one to RAX and reaches RET. The proof bounds the actual sum of
the widths and includes the terminator in the returned size.

This projection takes decoded strings in the stated visit order and
uses the fixed width and return templates. Binding each visit to the
live machine state, including initialization of R8, and verifying
the API effects on the growing allocation path remain open.

### Linked measure call

The argMeasureRun claim starts at the selected pointer preparation
instruction. At entry + 967 it projects the scale-eight argv load
from R14 + RSI × 8. At entry + 988 it loads argv[0] from R14. At
entry + 1011 it saves the environment cursor from RCX at RSP + 96.
The linked templates are checked before preparation. The three CALL
encodings at 971, 991 and 1016 are checked in the resulting memory. Each CALL
targets entry + 1331 and saves its own next address at caller RSP − 8.
The caller supplies a terminated span at the selected pointer, disjoint
from the cursor save and both return slots. The proof derives RCX,
transports the span across preparation and the first push, and checks
the eight bytes of XOR R8D,R8D and CALL before the second push.
The inner CALL targets entry + 1345 and saves
entry + 1339. Both the input and the subsequent instruction fetches must
miss that eight-byte slot. With R8 zero, encode clears EAX, reads the
terminated span from post-push memory and counts without output writes.

The claim checks the linked reader, width, guard and loop tail templates
in the post-CALL memory, the return value and restored RSP at the inner
RET, then the five bytes of the ADD in the resumed memory. It checks one
call with a caller-supplied valid span.

The continuation projects the ADD at entry + 1339 using the resumed
RAX and RSP. It writes the low 64 bits of the sum to RSP + 112 and
preserves the outer return word and the two environment slots. RSP
here still includes the outer return address. The following RET byte
at entry + 1344 is checked in memory after that write. The outer RET
reads the address saved by the selected CALL and restores caller RSP.
The loop guards and visit order remain separate from this proof.

The measureMemory conclusion compares the entire memory after the
outer RET with one measureOne step of the traversal model. The linked
claim discharges its measureSave premise using the preparation step.
Equality includes the environment cursor store when selected, both
popped return words, the updated total and all other bytes.

### Measurement environment loop

The measurement loop reuses the conversion loop's TEST and JE at
entry + 1006, followed by the same cursor reload, scan, decrement and
back edge at entry + 1021. The two loops are 560 bytes apart. The
linked claim checks the test before the call and reads it again with
the scan template after both returns and the write to the total.

For a positive 64-bit environment count, measureCycleRun recovers
the saved RCX at RSP + 96 from measureOne. The input must also miss
the total slot at RSP + 104 because the scan rereads the span after
the ADD. The scan stops after the terminating zero, and RSI decreases
by one. The back edge reaches entry + 1006, where a remaining count
of zero selects 1042 and a positive count selects 1011. This proves
one iteration given an input span and the current count.

### Environment measurement order

[MeasureBlock.antt](MeasureBlock.antt) connects the successful argCount
case to a traversal of the same nonempty UTF-16 strings. It assumes
each string, including its NUL, misses the interval from RSP − 16
through RSP + 111. The count store, total initialization, argument
measurements and repeated path preserve these input bytes. The first
pointer and count come from the two frame words after that prefix.

The measureVisits trace checks the gate at each step. Each reader sees
the memory after the cursor save and both pushes. Each subsequent scan
uses the saved cursor and bytes after the total update. The next visit
starts at the exclusive end of that scan with a decremented count. An
empty block goes directly to the zero-count exit. The final memory
equals measurePass with a cursor table derived from the counted spans,
so the same state supplies the byte budget and conversion handoff.

This trace uses the measureOne memory projection and fixed instruction
templates. It does not execute a linked instruction stream recursively.
The single-call claim separately checks linked bytes. The
argument visit order is covered below. The allocation path remains open.

### Argument measurement order

[MeasureArgv.antt](MeasureArgv.antt) extends the successful argCount
case with a supplied Windows argument table at R14. The caller provides
a nonnegative signed 32-bit argc at RSP + 64 equal to the span count.
Each eight-byte pointer and its NUL-terminated input must be outside
the measurement frame and return slots. The strings may alias one
another and need not be contiguous.

The argvVisits trace starts at index zero. Each comparison reads argc
from the current memory. For an in-range index it loads the pointer
at R14 + 8 × RSI and checks the UTF-16 reader after both pushes.
The increment cannot wrap under the signed count bound. At the exit
the path branch skips the extra call for an empty list. Otherwise it
reads the first pointer again from the memory left by the argument
loop. That step ends in the same measurePrefix memory that starts the
environment trace. Both parts use the same byte budget and final state.

This projection assumes a valid table from the command-line API.
It checks visit order and memory effects using fixed instruction
templates. Per-visit linked fetches and the growing allocation path
remain separate.

### Allocation decision after measurement

[MeasureSize.antt](MeasureSize.antt) projects the 74 linked bytes from
entry + 1042 through the JBE ending at entry + 1116. The argSize claim
takes the same decoded inputs, cursor table and post-count memory as
the traversal. It requires the code in that memory to match the image
and lie outside the measurement frame and return slots. It proves
that these bytes remain available after the entire measurement pass.

The decision reads the 64-bit total at RSP + 104, the environment
count at RSP + 80 and the 32-bit argc at RSP + 64. The signed argument
count must be nonnegative, the environment count below 2^47 and the
byte budget below 2^50. The model uses the linked bias and sign-extended
masks, the minimum string space, pointer scale and alignment, and the
two branch displacements. It proves that both capacities must fit
for reuse at entry + 353. Otherwise execution selects entry + 1116.
The following VirtualFree and VirtualAlloc calls are outside this claim.

### Growth requests and WinUser replay

[Grow.antt](Grow.antt) uses the sizeResult from the two capacity
guards when reuse is false. It checks the release setup at entry
+1116, the EAX test at +1139 and, only after successful release, the
allocation setup at +1143 and the RAX test at +1164. The generated
claim fetches each template in its own memory phase. It assumes the
code in that range is unchanged by the intervening API call.

The request uses the initial stack address, zero size and MEM_RELEASE.
Only the low 32 bits of the release reply select the next branch.
Failure selects entry +1198. Success requests a null base, the computed
replacement length, MEM_RESERVE | MEM_COMMIT and PAGE_READWRITE. A
null allocation selects +1198 and a non-null result selects +1169.

[GrowReplay.antt](GrowReplay.antt) extends the temporary WinUser.Tests
module. The pinned model and its API rows are unchanged. The projection
constructs events for the decoded request values and proves the length
equals argTotal. The closed WinUser cases use a synthetic initial stack
at 0x10000 and a 67,174,448-byte replacement. They check same-address
reuse, allocation failure, release failure with nonzero upper bits,
an interior release and a misaligned replacement. The replay checks
those examples only. Register transfer to the API, effects on memory
and the post-success limit store require separate proofs.

### Replacement stack handoff

On successful release and a non-null allocation, argGrow checks the
24 bytes at entry +1169 in the supplied post-allocation memory. Given
a 16-byte aligned base, an exclusive allocation end at most `2^64` and the computed
capacities preserved across both calls, growPlace derives the first
string address and the exclusive limit from the two LEA displacements.
The new frame word at RSP + 88 reads back as the allocation end minus
argSlack. The table remains aligned and the string area accommodates
the measured total plus the optional empty-path byte.

The five bytes at entry +1193 are checked after the limit store, with
a separate condition that the store misses those bytes. The signed
displacement resumes conversion at entry +353. This argument verifies
address calculations and the projected store. Ownership and writability
of the supplied memory remain external.

### Startup failure

Given either growth failure at entry +1198, argFailure checks the
GetStdHandle request for standard error. The two relative branches for
zero and INVALID_HANDLE_VALUE both skip the write and select entry +936.
For other 64-bit handles, the checked bytes copy RAX to RCX and address
the 66-byte CRLF-terminated diagnostic at entry +1265. The output count
uses RSP +64. After storing a null OVERLAPPED pointer at RSP +32, the
proof reads back that word and checks the WriteFile call and message
in the resulting memory. It assumes the store misses both ranges.

After WriteFile returns, the checked jump selects the same ExitProcess
request with status 1 regardless of the write result. These are conditional
instruction and memory projections. The caller supplies preserved code
and data across API returns. They establish neither delivery of the message
nor actual process termination.

### Diagnostic replay

The WinUser examples use the linked standard error selector, handle
branch, diagnostic bytes, length and exit status. Each trace starts in
the model's initial state. A null or invalid handle goes directly to
ExitProcess. For a synthetic handle of 84 the model permits a complete
write, a ten-byte partial write and a failed write reporting zero bytes.
All five traces permit status 1. The replay rejects a reported count of
67 for a 66-byte request and an observed status of zero after a full
write. These closed examples exercise the pinned model separately from
the allocation traces. They assume the request arguments and replies,
including a writable four-byte count buffer.

### Growth failure through exit

The growthExit examples also run allocation, release, optional replacement,
standard error lookup, optional write and the ExitProcess request in a
single WinUser state history. The decoded EAX test controls whether the
trace requests a replacement. The computed branch must select entry +1198
before the diagnostic can justify status 1.

The fixtures cover release failure with nonzero upper bits, allocation
failure, absent standard error and a partial write. The combined check
rejects an interior release even with a valid diagnostic, a wrong observed
status and a successful replacement followed by the failure path. This
connects the two event sequences for the synthetic allocation example.
It still assumes the call arguments and return values and does not model
the intervening machine memory as WinUser events.

### WriteFile entry on the diagnostic path

For a handle that reaches the write, argFailure now includes a conditional
WinCall Starts proof. The linked message at entry +1265 supplies all 66
bytes. The four-byte indirect call returns to entry +1260. The model
pushes that address below the original RSP and reads back both the return
word and the fifth argument. The null pointer at the caller's RSP +32
is at the callee's RSP +40. The proof checks the target at import slot
11 and the message after the push, given their separation from that write.

The supplied WinCall moment must agree with the projected bytes, target,
stack and argument registers. The low DWORD of R8 carries the count and
R9 addresses the four-byte output at the caller's RSP +64. The caller
supplies the import name, buffer permissions and separation, stack space,
control state and noninterference assumptions. This proves entry under
those conditions. Register execution up to that moment
remains an assumption.

### WriteFile return on the diagnostic path

For every Foundation Returns witness for this same call and thread,
WriteResume derives the continuation at entry +1260, restoration of the
caller stack pointer and preservation of R15. Only the low 32 bits of
RAX carry the result. The result does not select the continuation.

When the reply supplies a four-byte output for argument index 3 and
other threads leave the four bytes alone, the caller sees those bytes
at its original RSP +64. The proof uses the incoming R9, so it does
not assume that the callee preserves a volatile register. It supplies
no count when the reply omits that output. The caller must still
establish that the return occurred and that the jump and exit code
remain available in the returned memory.

### ExitProcess after a startup failure

The skipped-write and post-write branches each check the shared exit
sequence against their own memory. The immediate decoded at entry +937
must be 1. The three-byte call through slot 0 at entry +941 pushes the
address of the UD2 at entry +944. The proof checks that push and the
import target after the push, given their separation.

FailureExit establishes WinCall Starts for ExitProcess under the supplied
machine view, import identity, register, control, stack and concurrency
conditions. The post-write branch can use the memory seen by the returning
thread if its code preservation premise holds. These are conditional entry
facts. No normal return from ExitProcess is used or asserted.
