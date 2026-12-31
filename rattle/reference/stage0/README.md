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

On x86-64 Linux with `JOBS=2` and `JOB_MEMORY=4`, splitting the imports of `std` reduced the largest process for that step from 3.48 to 2.56 GiB. The sum of the import step times grew from 44.62 to 61.30 seconds. Cutting the compiler's items into batches still needed 7.29 GiB in one process. These are measurements on the compiler at `6715e4085` with and without the change. The job setting does not cap the memory of every step.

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
