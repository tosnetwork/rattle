# Compiling from source with AnTT

Copyright 2026 Anthropic PBC<br>
Copyright 2026 TOS Network

<!-- Modified by TOS Network in 2026. -->

`stage0.sh` takes Rattle source to an x86-64 Linux executable, using only AnTT, Bash and the GNU utilities. The grammar's spec parses, the reference resolves, types and elaborates, the typed body's spec lowers to MIR, and [the backend](../../bootstrap/README.md) writes the machine code.

```sh
cat > crates <<END
core library/core/src/lib.rt
os library/os/src/lib.rt
access library/access/src/lib.rt os
heap library/heap/src/lib.rt os
global library/global/src/lib.rt
alloc library/alloc/src/lib.rt global
std library/std/src/lib.rt os access heap global alloc
app app/main.rt std
END
reference/stage0/stage0.sh --unproved crates ./app
```

Each line of `crates` has a crate's name, its root file relative to that list, and the earlier crates that it uses. The first is `core`. The last has `main`, which returns a `u8` or an `ExitCode`.

`core` alone takes a few minutes, and the compiler about two hours on 12 cores. For large crates, stage 0 writes each import round to the work directory. The next process replays earlier macro expansions with the saved bindings. Use a fresh work directory after changing source files or switching between versions of stage 0.

We measured two concurrent source bootstraps on x86-64 Linux, each pinned to two
logical CPUs with `JOBS=2` and `JOB_MEMORY=4`. Both started with fresh stage 0 work
directories on `6715e4085`. One included the split imports. Both used
[`compile_with_antt`](../../bootstrap/steps.sh), which invokes `stage0.sh --unproved`
to build the first compiler. GNU time recorded elapsed seconds (`%e`) and maximum
resident set size in KiB (`%M`) separately for each AnTT process.

| Step | Original | Split imports |
| --- | ---: | ---: |
| Peak RSS of the largest `std` import process | 3.48 GiB | 2.56 GiB |
| Sum of elapsed times for the `std` import steps | 44.62 s | 61.30 s |
| Peak RSS of the process that cuts items into batches (`StepEnds`) | 7.29 GiB | 7.29 GiB |

The split run had three import rounds and a final merge for `std`. Step times can
overlap. A single process can exceed `JOB_MEMORY`, and concurrently running
processes can use more memory together. These numbers do not measure total host
memory or a run with proofs enabled.

| Variable | Meaning | Default |
|---|---|---|
| `JOBS` | How many copies of AnTT run at once | 8 |
| `JOB_MEMORY` | How many GiB each may take. A batch that needs more is run again, with fewer jobs. | 4 |
| `MAX_TYPE_DEPTH`, `SEARCH_DEPTH`, `MAX_MACRO_DEPTH` | The limits, as the compiler's options of those names give them | The compiler's |
| `SKIPPED`, `UNCOMPILED` | Files that list the items which may be skipped, but for functions' bodies, and the functions which may be left uncompiled | Any may |
| `WORK` | A folder for the steps' results. A run goes on from what is there, so empty it when the source changes. | A new one |

A function, constant or static that the reference refuses is skipped with a note, and is an error only if the program needs it. The program has every static that isn't skipped, so it needs all that those name. So is a function, or any item outside the dialect, whose header is refused. So is an impl, but a function that calls through that overflows as it starts. A look-up passes over a refused header, which can be wrong code with only that note, so give `SKIPPED` where it matters.

A function with over 500 variables isn't checked after elaboration, so a bug of the reference that is an error in a short function can be wrong code in a long one.

Lowering's time and memory grow with the square of a function's length, and elaboration's with the product of a guarded pattern's alternatives. In a generic function, a constant array is built again each time that it is indexed.

It is only for programs that the compiler accepts and that don't panic. It checks no borrows, contracts, impl headers, exhaustiveness, `Send` or `Sync`, and an operator that overflows has no defined result, even in the Rust dialect. `bootstrap/README.md` lists what the backend leaves out.
