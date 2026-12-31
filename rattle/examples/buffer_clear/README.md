# What does filling a buffer with zeroes guarantee?

Copyright 2026 TOS Network

For a mutable slice of bytes, [`fill(0)`](../../library/third_party/rust/core/src/slice/edit.rt) specifies the resulting values. Reading those bytes after the call gives zeroes. The contract does not require physical stores to survive optimization after the last read. Similarly, [`Vec::truncate(0)`](../../library/alloc/src/vec.rt) can just update the length for bytes. It gives no guarantee about the contents of the allocation's spare capacity.

## Reproduce the difference

[clear.rs](clear.rs) uses synthetic data. The two functions initialize 128 bytes, pass their address to the same out-of-line sum, fill the array with zeroes and return the original sum. Only `probe` reads the bytes again. Its second sum must be zero. The largest possible sum is 32640, so it fits in a u32.

Run from the Rattle language directory on a supported Linux host with the compiler and GNU objdump installed. This is an unproved code generation experiment.

```bash
out=$(mktemp -d)
build/rattle build -O3 --no-fallback --threads 2 --unproved --crate-name app \
    --library-crates core,os,access,global,alloc,heap,std \
    core=library/core/src/lib.rt os=library/os/src/lib.rt,core \
    access=library/access/src/lib.rt,core,os global=library/global/src/lib.rt,core \
    alloc=library/alloc/src/lib.rt,core,global heap=library/heap/src/lib.rt,core,access,os \
    std=library/std/src/lib.rt,core,access,alloc,global,heap,os \
    app=examples/buffer_clear/clear.rs,core,std --output "$out/clear"
"$out/clear"
"$out/clear" a b
objdump -d "$out/clear" | sed -n '/<app::probe>:/,/^$/p; /<app::last_use>:/,/^$/p'
```

Both runs should exit successfully without output. Inspect the assembly too. A correct returned sum alone says nothing about the final writes.

With compiler sources and libraries at `17b12c677` on x86-64 Linux, a diagnostic CLI emitted the following code at O3. The exact instructions and addresses can change.

| Function | Before the first sum | After the first sum |
|---|---|---|
| `probe` | Four 32-byte stores to the stack | Zeroed XMM registers and eight 16-byte stores at offsets 0 through 112 in steps of 16, then a second sum |
| `last_use` | Four 32-byte stores to the stack | Return-value move, stack adjustment and return, with no store or call |

The first stores establish that both arrays existed in memory in this build. The second read makes the result observable in this example. Adding a read or an inlining hint provides no general erasure guarantee.

## Scope of a proposed explicit clear

Rattle does not currently offer the following contract. An explicit clear of a live, exclusively borrowed mutable byte slice would have to guarantee both a zero result and an observable overwrite of every byte of the supplied storage before normal return, even when the next operation releases the storage. The operation would cover exactly the slice, preserve its length, leave neighboring bytes unchanged and perform no access for an empty slice. Callers would have to clear the intended region while it is still live. The guarantee would exclude interrupted calls, earlier copies, registers, spills elsewhere, unused allocation capacity outside the slice, swap and snapshots.

A proof would need to track the overwrite as an effect through optimization and code generation, preserve its order relative to release and verify the final stores on each target. A postcondition on values alone cannot establish this. Useful checks would include empty and unaligned subslices, guard bytes on both sides and optimized last-use paths with and without a following read.

The [threat model](../../docs/THREAT_MODEL.md) excludes timing and side channels. Even a retained overwrite would give no bound on latency or guarantee of data-independent branches, memory access patterns, cache behavior or execution time. This example establishes no constant-time property for comparison or selection.
