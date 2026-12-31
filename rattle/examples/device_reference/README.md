# One operation for a device model

Copyright 2026 TOS Network

Start with one input buffer and one disjoint output buffer of the same length
`n`. Each invocation has a global index `i`. If `i < n`, it reads one unsigned
32-bit word and writes its bitwise complement to the corresponding output
word. Otherwise it performs no buffer access. This is a proposed specification
for a future target. The executable here runs sequentially on x86-64 Linux.

## Check the reference

From `rattle/` after [building the compiler](../../README.md#building-from-source), run

```sh
bazel test --define checked=off --nocache_test_results //examples/device_reference:all
```

The [Rattle function](src/main.rt) requires equal lengths. Its in-range
postcondition specifies the entire new output as one list update, using
`4294967295 - input[i]` for the complement. The [proof](proofs/Lib.antt)
relates the indexed read to the value in the contract. The out-of-range
postcondition preserves the old output. The code branches before indexing.
Unchanged output alone would allow a redundant read, so a device proof
would also have to constrain the access trace.

The driver checks an empty input, indices at and beyond the end and four
valid invocations in the order 2, 0, 3, 1. The words include zero, one, the
high bit and all bits set. The tests run two native builds and the interpreter.

## What the device would have to implement

1. **Dispatch.** Use one dimension. For group size `w > 0`, compute
   `i = group * w + local` with `0 <= local < w`. Validate that the largest
   launched index fits the index type, that every valid index occurs exactly
   once and that padding lanes exit before forming an address. For an empty
   dispatch the host can complete immediately.
2. **Instructions.** Give the index arithmetic, unsigned comparison,
   conditional branch, load, 32-bit complement, store and return precise
   semantics. The host and device must agree on byte order and the width of
   each word. Reject a dispatch if any required byte offset or address wraps.
3. **Memory.** Require live, four-byte-aligned regions of at least `4 * n`
   bytes each. Keep the input immutable. The only write by lane `i` is to
   the four bytes starting at `output_base + 4 * i`. Distinct active lanes
   therefore write disjoint ranges and no write can change an input read.
   An instruction-level proof must establish these facts for the emitted code.
4. **Host interaction.** Publish the initialized input before submission.
   Keep both allocations live and prevent conflicting host or device accesses
   until the work has stopped. A successful completion event must order all
   stores before the host reads the result. With separate device memory,
   include the input upload and output download in that ordering. On failure
   or device loss, discard the result and wait for a safe reclamation point.

Given those conditions, a successful dispatch would leave every output
word equal to the complement of its initial input word. For each index, its
unique writer computes that value and no other lane can overwrite it.
This argument assumes the device execution and completion semantics above.
It gives no termination guarantee or result for failed submissions.

The scope excludes aliasing, shared scratch memory, atomics, barriers,
cross-group communication, floating point, device allocation and multiple
devices. No GPU code is emitted or run. The current
[`IsCompiledFrom`](../../compiler/backend/refinement/linux/specs/Executable.antt)
requires x86-64 and Linux system calls. Extending it would require a device
instruction model, a refinement proof from the chosen intermediate language
and a separate contract for the host interface.
