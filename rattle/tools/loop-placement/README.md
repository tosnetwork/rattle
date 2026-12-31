# Loop placement when collecting proof artifacts

Copyright 2026 TOS Network

This Linux x86-64 experiment checks whether requesting the TOS Network
`proof_artifacts` output group changes any of eight published O3 programs.
It also compares those verdicts with `rattle build -O3 --unproved` at matching
loop offsets. A verdict covers the program under the usual
[trust assumptions](../../docs/THREAT_MODEL.md). The unproved programs have
no such guarantee. Run this fixture in a disposable checkout.

## Reproduce

Start in the `rattle/` workspace with a [built compiler](../../README.md#building-from-source),
Bazel 9.3.1, Python 3.10 or later, GNU objdump and an executable temporary
directory. Select an available logical CPU in place of 7. The script pins
execution after building. It creates temporary Bazel packages under `tests/`
and removes them on exit. Avoid simultaneous builds in the same workspace.

```sh
python3 tools/loop-placement/run.py 7 > samples.tsv
```

On a shared host, `--before /absolute/path/to/check` runs a local executable
before each build, query or sample. A nonzero exit stops the experiment.
The check runs outside the timer.

The script builds library code, compiles eight unproved executables and
builds eight verdicts alongside `//library/core`. It repeats the Bazel build
with `--output_groups=+proof_artifacts`, checks the declared and materialized
core contracts, theorem and typing files, and compares the published
executables byte for byte. The second build can reuse cached actions. Build
times on stderr include tool startup and any cache work.

## Reading the measurements

Each executable updates 256 unsigned 32-bit values 100,000 times. It checks
every result and prints the last value, 76500001. A separate function runs
once before the kernel. Varying its length moves the kernel. The driver
checks that function's output too.

The timed process includes startup, the preliminary function, the kernel,
checks, printing and exit. The TSV records wall time in milliseconds.
Round zero warms up all 16 programs. Each subsequent round uses a shuffled
order with a fixed seed. The median for each mode and offset includes two
programs per round for 24 rounds.

The script checks the first 179 bytes of `app::accumulate` against the
measured instruction sequence before timing. The four-way unrolled loop
jumps back to entry + 0x3b. Entry + 0x0e is the scalar remainder. The TSV
reports the unrolled loop address modulo 64. A compiler change can move
either loop or change its instructions. If the check fails, inspect the
new disassembly before comparing times.

## Example on the TOS Network fork

At `04bb73559` with this fixture on an Intel Xeon Platinum 8455C, we used
logical CPU 7, Python 3.14.4, GNU objdump 2.38 and Bazel 9.3.1. We pinned
the entire driver with `taskset -c 7`, used Bazel batch mode with one job,
a local disk cache and `--define checked=off` to check from source. Other
work ran on the host. The compiler executable's SHA-256 was
`a4eddb198f5f314774f19ea621e891011e4d23f77889cd80a038e40036dfaaa7`.

The library code build took 14.198 s. Each unproved compile took
0.308–0.324 s with those libraries available. Building the eight verdicts
and core together took 104.583 s. Repeating the build with the additional
output group took 18.157 s with warm caches. All three core proof files
were present and the eight published executables were unchanged.

| Loop address mod 64 | Unproved median (ms) | Verdict median (ms) |
| ---: | ---: | ---: |
| 11 | 8.978 | 8.979 |
| 27 | 8.990 | 8.956 |
| 43 | 9.034 | 9.016 |
| 59 | 9.010 | 9.001 |

Each cell summarizes 48 measured runs. For a fixed source, the two modes
placed the loop 32 bytes apart modulo 64. Matching offsets therefore pairs
different preliminary function lengths. Other code moves too. These
measurements do not establish a general speed advantage for either mode.
