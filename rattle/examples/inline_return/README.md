# Returning an owned match with an optional redirect

Copyright 2026 TOS Network

A lookup returns an id, a path length, storage and a reference to a drop
counter. In this run a 256-byte inline path caused a stack copy even when
every lookup returned an empty path. Wrapping the array in an `Option`
still produced the copy. Boxing avoided that copy but made a 16-byte path
more expensive when every lookup needed an allocation.

This isolates one question from [the router report by @saromanov](https://github.com/anthropics/rattle/issues/158).
There is no route traversal or parsing here. The three representations use
a zero-filled array on absence, an optional array, or an optional boxed
array respectively. Only present paths expose bytes.

## Reproduce

On Linux x86-64, from the inner `rattle/` directory, choose an allowed CPU
and a fresh output directory. Use Python 3 and GNU objdump. Keep commas
out of paths because the compiler uses them to separate dependencies.

```sh
out=$(mktemp -d)/results
taskset -c 7 python3 examples/inline_return/bench.py "$out"
grep -E 'call.*<app::(lookup|consume)>' "$out/inline256.asm"
```

Set `RATTLE` to override `build/rattle`. The driver combines common.rs, one
storage implementation and a capacity constant into each source. It keeps
sources, executables, disassembly and times.tsv. It uses the Rust dialect
with `-O3 --no-fallback --threads 2 --unproved`. No theorem covers this run.

Argument 0 checks all 256 fill bytes in both states for each binary. It
checks id, length, presence and every visible byte after a move, with no
drop before explicit destruction and exactly one afterwards. This counts
outer Match destructors only. It cannot detect allocator leaks.

Each timed process does one million lookups. Every k-th lookup redirects
for k = 1000001, 16 or 1. A borrowed consumer sums the id, length and
both endpoint bytes when present. Python checks the sum independently
and the process checks one million drops. Measurements include process
startup, initialization, allocation, destruction and output. Round zero
warms up each case. The next nine rounds alternate reverse and forward
order. Each cell gives median million lookups/s and [min–max elapsed ms].
Large spreads on this shared machine make close rankings unreliable.

## One run

Xeon Platinum 8455C, CPU 7, fork libraries at 84229d199, self-hosted
compiler from 3fcb01196, SHA-256
`a4eddb198f5f314774f19ea621e891011e4d23f77889cd80a038e40036dfaaa7`.

| Storage | Bytes | Never | Every 16th | Always |
|---|---:|---:|---:|---:|
| inline | 16 | 240.5 [3.06–4.73] | 355.1 [2.67–4.59] | 219.9 [3.44–5.32] |
| tagged | 16 | 385.8 [2.51–2.73] | 353.0 [2.68–3.87] | 190.1 [4.85–5.56] |
| boxed | 16 | 309.8 [2.90–4.31] | 228.9 [3.26–4.53] | 99.1 [9.61–10.76] |
| inline | 256 | 72.0 [13.77–19.95] | 72.5 [13.76–13.89] | 72.1 [13.78–14.04] |
| tagged | 256 | 77.9 [12.78–16.71] | 74.7 [13.27–22.72] | 62.1 [16.05–21.92] |
| boxed | 256 | 315.6 [2.98–4.62] | 299.6 [3.27–4.71] | 98.3 [10.03–10.43] |
| inline | 4096 | 11.5 [49.02–93.35] | 20.4 [48.44–89.02] | 11.5 [48.34–87.39] |
| tagged | 4096 | 29.9 [32.48–68.50] | 14.4 [34.65–70.06] | 11.5 [49.67–89.24] |
| boxed | 4096 | 212.4 [3.68–4.84] | 136.7 [7.17–7.53] | 20.1 [48.95–52.45] |

## Where the copy occurs

Find the call to `app::lookup` followed by `app::consume` in `app::main`.
The other lookup calls check values. Addresses below are hexadecimal
and can change with the build.

* At 16 bytes, inline and tagged results spill registers to the stack.
* At 256 bytes, between 157bc and 15842 in inline256, eight 32-byte
  vector stores plus a 16-byte and an 8-byte store transfer 280 bytes
  from return storage to the local match. Between 157b7 and 15832 in
  tagged256, nine 32-byte stores transfer 288 bytes. Neither sequence
  branches on presence.
* At 4096 bytes, both start after the call at 1546b. Four 32-byte loads
  and stores per iteration advance by 0x80 until the 4096-byte block
  is copied. Inline adds 24 bytes and tagged adds 32 bytes.
* All three boxed callers store four scalar results, independent of
  capacity. Inspect 15677 through 15694 in boxed256. The heap allocation
  for a present path happens inside the lookup.

The return lowering in
`compiler/backend/codegen/optimizing/lowering/src/call/results.rt`
(lines 141–193) is unchanged between 3237c1496, 3fcb01196 and 84229d199.
It can reuse a destination or write a value by address, or return in
registers. The observed caller copies depend on this particular call
and borrow pattern. The timings cannot isolate the latency of a copy
or predict a router speedup.
