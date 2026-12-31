# Checked and wrapping matrix multiplication

Copyright 2026 TOS Network

This example follows [the i-k-j loop reported by @CS21B043](https://github.com/anthropics/rattle/issues/128).
In the [Rust dialect](../../docs/REFERENCE.md), ordinary integer overflow
panics. Changing to wrapping arithmetic permits a different result on
overflow. Use it only when the application accepts modular arithmetic.

From the inner `rattle/` directory on Linux x86-64, choose an available
CPU. Use Python 3.8 or later and GNU objdump. The two intentional panics
can generate core dumps, depending on system configuration.

```sh
out=$(mktemp -d)/results
(ulimit -c 0 && taskset -c 7 python3 examples/matrix_overflow/bench.py "$out")
grep -E 'imul|jo |vpmulld|vpaddd' "$out"/*.asm
```

The driver uses `build/rattle` or the executable named by `RATTLE`.
Use paths without commas and a new output directory. Inspect the two
generated sources, binaries and disassemblies there. Only the multiply-add
expression changes. The build uses `-O3 --no-fallback --threads 2 --unproved`.
These are runtime checks. No theorem covers the binaries.

## What to check

* Mode 0 compares every cell of a 128 by 128 signed product with Python
  integer dot products. The two inputs have magnitudes at most 48 and 44.
  Even after 32 accumulations, each partial sum has magnitude at most
  32 × 128 × 48 × 44 = 8,650,752, which fits in i32.
* Modes 2 and 3 isolate overflow at column 127 of the first row. The
  checked executable must fail with the matching multiply or add panic.
  The wrapping executable must produce −2 for MAX times 2 and MAX for
  −1 plus MIN, with every other cell zero.
* Mode 1 times 32 accumulations into the same destination per process.
  Each checksum must equal 32 times the sum from the Python reference.
  Timing includes startup, initialization, the checksum and output.
  The first pair warms up both cases. Nine measured pairs alternate order.

## Observed on one machine

Linux x86-64, Xeon Platinum 8455C, CPU 7. Libraries at 84229d199 and
self-hosted compiler from 3fcb01196, SHA-256
`a4eddb198f5f314774f19ea621e891011e4d23f77889cd80a038e40036dfaaa7`.
The local runner included a host availability check per launch.

| Update | Instructions in app::multiply | Checksum | Median ms | Range ms |
|---|---|---:|---:|---:|
| Checked | scalar imul and two jo branches | 422400 | 36.994 | 35.674–37.242 |
| Wrapping | YMM vpmulld and vpaddd | 422400 | 5.688 | 5.555–7.138 |

Both checked panics ended with SIGILL on this host. The driver checks
the operation in the diagnostic and requires failure, allowing the
termination signal to vary. Inspect the generated assembly for each new
compiler. The driver checks values and panics independently of instruction
selection. This comparison does not establish vectorization of the checked
loop or guarantee similar timing on another machine.
