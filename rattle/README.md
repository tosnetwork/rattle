# Rattle

Copyright 2026 Anthropic PBC<br>
Copyright 2026 TOS Network

<!-- Modified by TOS Network in 2026. -->

This folder contains the Rattle language: its compiler, program logic, standard library and examples. If you are new to Rattle, build the compiler below and then read [the guide](docs/GUIDE.md).

## How it works

- **Contracts**: Functions declare `requires` and `ensures` contracts written in AnTT. The compiler turns each function into proof obligations, discharges the routine ones from the borrow checker, and leaves the rest to a tactic or [handwritten proof](docs/BY_HAND.md).
- **Verified unsafe code**: `unsafe` blocks are verified along with everything else, so a verified program without foreign code has no undefined behavior.
- **A Rust dialect**: Rattle supports a Rust dialect, similar to how Rust handles editions. You can start from [ordinary Rust](tests/dialect/README.md) without contracts and get memory safety proofs, often without manual proof effort.
- **A verified backend**: Proofs are about MIR, the compiler's intermediate representation, and [the backend's theorem](compiler/backend/refinement/README.md) carries them down to the executable for programs without foreign code. The front end, which lowers source to MIR, is proven memory safe apart from its calls into AnTT, but we trust it to be correct.
- **Self-hosting**: The compiler is written in Rattle and [bootstraps from AnTT](#bootstrapping).

## Bootstrapping

The Rattle compiler is written in Rattle, so something else has to compile it first. We use AnTT for this, which means that you can [build the whole toolchain from source](#building-from-source) without a prebuilt Rattle binary.

1. **Build AnTT**: Cargo builds AnTT, which can run programs as well as check proofs. This currently trusts the production implementation of AnTT in Rust.
2. **Build a first compiler**: AnTT runs a small Rattle compiler that is itself written in AnTT, with a reference front end and a simple, verified backend. This compiles the real compiler's source into an executable.
3. **Self-host**: The compiler then rebuilds itself multiple times, ending with two O3 builds that must match byte for byte.

The final `rattle` executable is not verified, since it statically links AnTT and we build it without checking proofs. To avoid trusting it to check its own backend, we also [recheck those proofs](bootstrap/recheck/README.md) with AnTT alone. See [the bootstrap's README](bootstrap/README.md) for each stage and what is trusted.

## Limitations

Rattle only supports x86-64 Linux. The language and standard library are [incomplete](docs/GUIDE.md#what-is-missing).

A verified program can still abort by running out of stack or heap, and the backend's theorem allows a stack overflow at any call. [The threat model](docs/THREAT_MODEL.md) enumerates the trusted base and lists known holes.

## Getting started

You will need x86-64 Linux with AVX2, 16 GiB of memory, about 10 GB of disk, network access, gcc, and [Bazelisk](https://bazel.build/install/bazelisk) installed as `bazel`. [Build the compiler from source](#building-from-source), which takes four to six hours and also needs rustup and 32 GiB of memory, and then run the following from this folder. See [the x86-64-v2 evaluation](docs/X86_V2.md) for the full CPU assumptions and a scalar example that fails on an older processor model.

```sh
echo hello | bazel run //tests/programs/cat   # prove a program that copies its input, and run it
bazel test //tests/runner/stack:stack_test    # run a crate's #[test] functions
```

The first build checks the logic and standard library, which takes about 5 minutes on 12 cores. [Prove two calls in a separate Bazel module](tests/outside/README.md) walks through a failed goal and its correction.

### Reproducing the Linux example

We ran the following check on Ubuntu 22.04.5 LTS on an Intel Xeon Platinum 8455C with AVX2.
The host had GCC 15.2.0, Bash 5.1.16, GNU coreutils 8.32, Python 3.14.4 and Bazelisk 1.27.0.
Use Bazel 9.3.1 as pinned in `.bazelversion` and the Rust nightly dated 2026-08-15 in
`../antt/rust-toolchain.toml`. Keep the sibling source trees together. On other hosts, use an
x86-64 Linux guest that exposes AVX2. The compiler still targets x86-64 Linux. We tested native
Linux only.

After the [source build](#building-from-source), run this from `rattle/` with proofs enabled.

```sh
bazel test --jobs=4 --nocache_test_results //tests/programs/cat:cat_test
wc -c bazel-bin/tests/programs/cat/{cat,cat.theorem}
```

The test feeds the program its own source and compares the output byte for byte. On our run,
Bazel reused 49 cached actions and completed 12 actions in 5.84 seconds. The executable took
79,592 bytes and the theorem file took 2,841,138 bytes. These measurements cover an incremental
example build with an existing compiler. Allow for the initial build costs above on a fresh host.

For a program that chooses its own allocator, [trace the exit status of `bare`](docs/BARE.md)
from a contract on `main` to a Linux process. The walkthrough includes two failing controls.

## Keeping a library's proof files

A cache hit can leave intermediate proof files out of `bazel-bin`. To request a proved library's own
`.contracts`, `.theorem` and (when produced) `.typing` files, add the `proof_artifacts` output group.

```sh
bazel build --output_groups=+proof_artifacts //examples/rounding
bazel cquery --output=files --output_groups=proof_artifacts //examples/rounding
```

For CI jobs that archive these files locally, use `--remote_download_outputs=toplevel` with the build
command above. With `--remote_download_outputs=minimal`, a remote cache hit can leave selected
files in the cache unless a local action needs them. The query lists declared outputs without
downloading them.

The `+` keeps the usual build outputs and checks. The group lists only this target's files. Request
`//examples/rounding:rounding.tests` separately for the crate with its tests. A cached result carries
the same [trust assumptions](docs/THREAT_MODEL.md) as in a normal build.

When running `rattle typing` directly, pass `--contracts` for transitive dependencies too.
If a typing check fails at `PartPasses`, the compiler can list interfaces recorded by the
theorem whose crates have no matching contracts in this invocation. Check these inputs
before changing type depth. An untracked theorem has no interface list to compare.
An AnTT step limit still gets its own diagnostic.

The [loop placement experiment](tools/loop-placement/README.md) checks that requesting
these files leaves eight O3 executables unchanged and compares their running times
with unproved builds at matching loop offsets.

## Building without proofs

`rattle build --unproved` skips all proofs, which is the fastest way to iterate. Rattle makes no guarantees for these builds, and even safe code can corrupt memory.

```sh
bazel build --output_groups=code //library/{core,os,access,heap,global,alloc,std}
build/rattle build --unproved --crate-name bank --output build/bank \
    --library-crates core,os,access,heap,global,alloc,std \
    $(for c in core os access heap global alloc std; do echo $c=bazel-bin/library/$c/$c.rti; done) \
    bank=tests/first_programs/bank/src/main.rt,core,std
build/bank
```

### Unreachable match arms

An unguarded binding such as `other` in `match x { other => 0, 3 => 1 }`
matches every value. The compiler warns at later arms and points back to
the binding. It reports up to 100 warnings per crate and shows one excerpt
when both patterns map to the same macro call. Use a qualified variant or a
constant if you meant to test a value.
A guard can fall through, and a final binding or wildcard is fine.

The `mir`, `object` (baseline), `bodies` and `build` steps print these warnings
to stderr when compiling source. Warnings leave the exit status and version 1
JSON error report unchanged. This check only covers bare bindings, not general
overlap between patterns.

### Machine-readable diagnostics

Add `--diagnostic-format json` to a single `build` or `theorem` invocation.
After argument validation, the compiler writes one JSON document to stdout.
It keeps the same exit status and human-readable diagnostics on stderr.
The default is `--diagnostic-format text`. Argument errors use text only.
JSON mode excludes `--incremental`, `--watch` and `--if-io-tests`.

Version 1 reports `version`, the total `error_count` and up to 100 entries in
`diagnostics`. Each entry has a `kind`, `severity`, `message`, `location` and
`macro_expansion`. A location gives a `file` and zero-based UTF-8 byte offsets
`start_byte` and `end_byte` (exclusive). Equal offsets mark a point.
An unavailable location is `null`. For expanded compiler errors the location
marks the outer call and the frames run from the innermost source outwards.
Proof errors use the prover's source location when available and have no frames.

A successful invocation gives `{"version":1,"error_count":0,"diagnostics":[]}`.
This covers only the requested step. The example above skips proofs.
Use `theorem` with the required logic inputs to report proof failures.

## Building from source

Bootstrapping the compiler takes four to six hours on 12 cores with 32 GiB of memory. You will need [rustup](https://rustup.rs), network access, Bash 4.4 or later, the GNU command line tools (coreutils 8.31 or later), and the x86 model in `../x86-model`. Then run:

```sh
(cd ../antt && rustup target add x86_64-unknown-linux-musl)
./bootstrap.sh
```

This builds AnTT with Cargo, uses AnTT to build a first compiler, and then rebuilds the compiler with itself four times, checking that the last two builds match byte for byte. The result is in `build/rattle`. A healthy run can be silent for an hour, and it prints a harmless note that some functions aren't compiled. After editing the compiler or the logic, run `./bootstrap.sh build/rattle` to rebuild from your existing compiler in about 45 minutes.

Large crates resolve their imports one round per AnTT process. This reduces peak memory for some imports at the cost of repeating work. It does not reduce the memory needed for the biggest individual step. See the [stage 0 measurements](reference/stage0/README.md) before choosing a job count.

To limit the number of simultaneous compiler commands, including both kinds of interface generation,
set `JOBS` to a decimal integer from 1 to 2147483647 without leading zeros.
The initial AnTT build also reads `CARGO_BUILD_JOBS` for Cargo's parallelism.

```sh
JOBS=4 CARGO_BUILD_JOBS=4 ./bootstrap.sh
```

The stage 2 image build runs Cargo in an isolated environment that clears `CARGO_BUILD_JOBS`.
It uses Cargo's configuration files or defaults. To bound that step as well, set `build.jobs`
in a Cargo configuration file visible from `../antt/`.

Without an explicit limit the compiler stages use `nproc`. The reference stage also accounts for
available memory when choosing its default. These limits count jobs, and one job can use several threads.
Run `bash bootstrap/check-parallelism.sh` with Python 3 to exercise the scheduler using stand-ins.
Run `bash bootstrap/check-crates.sh` to check dependency order and optimization arguments without compiling.

For a separate measurement we rebuilt from an existing compiler on the Linux host above with
both variables set to four. Stages 4 and 5 matched byte for byte. The run took 34 minutes and
3 seconds. GNU time reported a maximum resident set size of 6,226,660 KiB for a single process.
Concurrent processes can use more memory in total. This run trusted the initial compiler and
included other development changes, so allow the full time and memory above for a source build.

## Testing

The tests run unverified programs, so we recommend running them in a sandbox. These take about 90 and 45 minutes on 12 cores, and you should allow 32 GiB of memory and 100 GB of disk.

```sh
bazel test --define checked=off //...              # tests, and proofs of the logic, library and examples
bazel test //compiler:proved //compiler:verdicts   # the compiler's own proofs
```

The `rattle` executable checks these proofs itself, and it is not verified since it links AnTT and musl. You can [recheck the backend's proofs](bootstrap/recheck/README.md) with AnTT alone.

## Layout

| Folder | Contents |
|---|---|
| `compiler/` | The compiler, as ordinary Rattle crates |
| `library/` | `core`, `alloc`, `std` and the allocators, with their proofs |
| `logic/` | The semantics of MIR and the program logic, as AnTT libraries |
| `bootstrap/`, `reference/` | The backend and front end, written in AnTT, that bootstrap the compiler |
| `examples/` | Larger verified programs, such as [a compiler](examples/exprc/README.md), [zlib](examples/zlib/README.md) and [a ray tracer](examples/ray_tracer/README.md) |
| `tests/` | Compiler tests and [smaller verified programs](tests/programs/README.md) |
| `docs/` | The guide, the threat model, and references for [macros](docs/MACROS.md) and handwritten proofs |
| `tools/` | [The formatter](tools/format/README.md), [a tracer](tools/tracer/README.md) and other utilities |
| `bazel/`, `antt/` | Bazel rules and links to AnTT's libraries |
| `third_party/` | Ported code, and the licenses of the projects that Rattle builds on |

Each crate keeps its specifications in `specs/` and its proofs in `proofs/`. See [RELATED_WORK.md](RELATED_WORK.md) and [NOTICE](NOTICE) for the work that Rattle builds on.
