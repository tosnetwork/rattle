# AnTT with the system allocator on Linux

Copyright 2026 TOS Network

The ordinary Cargo and Bazel builds use mimalloc. To compare the same
checker with Rust's system allocator, the experiment below substitutes a
local package for the Cargo build. It leaves the repository lockfile,
source and default builds alone. The substitution is for measurement.
It does not select an allocator for Rattle programs or the bootstrap.

## Where the choice matters

* [antt](../crates/antt/src/main.rs), [antt-core](../crates/antt-core/src/main.rs),
  [antt-export](../crates/antt-export/src/main.rs) and
  [agda2antt](../tools/agda2antt/src/main.rs) install the global allocator.
  An embedded kernel uses its host's allocator. The [workspace](../Cargo.toml)
  enables `no_thp` to avoid asking for transparent huge pages. The
  [Bazel dependencies](../../rattle/bazel/antt_src.bzl) set that feature too.
* The [CLI](../crates/antt-cli/src/lib.rs) also calls `no_huge_pages`.
  Its thread-start diagnostic assumes a 1 GiB virtual address reservation
  by mimalloc. That estimate need not apply to the system build. A virtual
  reservation is distinct from resident memory. Allocation behavior also
  motivates [copying short lists](../crates/antt-bytes/src/bytes.rs)
  into right-sized blocks.
* [Stage 0](../../rattle/bootstrap/steps.sh) already redirects the package
  via `target/for-antt`. The [replacement](../../rattle/bootstrap/image/for-antt/lib.rs)
  exports the [image allocator](../../rattle/bootstrap/image/allocator.rs)
  under the name `MiMalloc`. It pools blocks and uses libc for large
  allocations. A package name alone cannot identify the allocator.
  The standalone musl build has its own reproducibility checks.

## Reproduce the Cargo comparison

Run in `antt/` on x86-64 Linux with the pinned Rust nightly, GNU time,
Bash and the locked dependencies already fetched. Use an absolute scratch
path without quotes and two disjoint sets of three allowed CPUs. The patch supplies the exact type and constructor
the four binaries import. Its empty feature accepts the workspace request
without changing the host's memory policy.

```bash
set -eu
d=$(realpath "$(mktemp -d)")
echo "$d"
mkdir "$d/shim"
cat >"$d/shim/Cargo.toml" <<'TOML'
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
[package]
name = "mimalloc"
version = "0.1.52"
edition = "2024"
publish = false

[lib]
path = "lib.rs"

[features]
no_thp = []
TOML
cat >"$d/shim/lib.rs" <<'RS'
// Copyright 2026 TOS Network
// SPDX-License-Identifier: Apache-2.0

pub use std::alloc::System as MiMalloc;
RS
build() {
    local kind=$1 cpus=$2 dest=$d/$1
    mkdir "$dest"
    cp Cargo.lock "$dest/Cargo.lock"
    args=(--config "resolver.lockfile-path='$dest/Cargo.lock'")
    if [[ $kind == system ]]; then
        args+=(--config "patch.crates-io.mimalloc.path='$d/shim'")
    else
        args+=(--locked)
    fi
    RUSTC_WRAPPER= taskset -c "$cpus" /usr/bin/time -o "$dest/time" -f '%e %M %x' cargo build --offline --release -j3 \
        -p antt -p antt-core -p antt-export -p agda2antt \
        --target-dir "$dest/target" "${args[@]}"
}
build default 12-14 & a=$!
build system 15-17 & b=$!
wait "$a"
wait "$b"
cat "$d/default/time" "$d/system/time"
cmp Cargo.lock "$d/default/Cargo.lock"
diff -u Cargo.lock "$d/system/Cargo.lock" || test "$?" -eq 1
```

Inspect the diff. Only the local mimalloc substitution and removal of
libmimalloc-sys, cc, find-msvc-tools and shlex are expected. Reject any
other registry changes. The binary should also lose the mimalloc symbols.
Never use the temporary lockfile to replace the workspace lockfile.

For each round run the following once per build, alternating which runs
first. Choose allowed CPUs on your host. Keep files separate even between
rounds of the same build.

```bash
measure() {
    local bin=$d/$1/target/release
    local cache=$d/$1/cache-$2
    mkdir "$cache"
    ANTT_CACHE_DIR="$cache" taskset -c 3 /usr/bin/time -f '%e %M %x' \
        "$bin/antt" check -j 1 lib
    taskset -c 3 /usr/bin/time -f '%e %M %x' \
        "$bin/antt-core" --kernel both "$cache"
}
for i in 1 2 3 4 5; do
    if (( i % 2 )); then
        measure default "$i"
        measure system "$i"
    else
        measure system "$i"
        measure default "$i"
    fi
done
```

## Compare individual core inputs

Run the following from the same shell. Use only the reviewed repository
fixtures. For each accept fixture naming axioms, pass precisely its own
explicit axiom declarations. No axioms are added for reject fixtures.
This compares the two CLIs and checks exit codes. The repository's
[fixture tests](../fixtures/README.md) also pin rejection reasons and
normal forms, which this comparison does not independently establish.

```bash
taskset -c 3 python3 - "$d" <<'PY'
from pathlib import Path
import os
import subprocess
import sys

root = Path(sys.argv[1])
for kind, expected in (("accept", 0), ("reject", 1)):
    paths = sorted(Path("fixtures", kind).rglob("*.core.antt"))
    if not paths:
        sys.exit(f"no {kind} inputs")
    for path in paths:
        names = [line.split()[1] for line in path.read_text().splitlines()
                 if line.startswith("axiom ")]
        flags = ["--allow-axioms", ",".join(names)] if names and not expected else []
        outputs = []
        for build in ("default", "system"):
            base = root / build
            result = subprocess.run(
                [base / "target/release/antt", "check", *flags, path],
                env=dict(os.environ, ANTT_CACHE_DIR=str(base / "fixtures-cache")),
                capture_output=True, timeout=20,
            )
            if result.returncode != expected:
                sys.exit(f"{build} {path} exited {result.returncode}")
            outputs.append((result.stdout, result.stderr))
        if outputs[0] != outputs[1]:
            sys.exit(f"different output for {path}")
    print(kind, len(paths))
PY
```

## Observations at 361cadef9

Linux x86-64, Xeon Platinum 8455C, glibc 2.35, rustc 1.99.0-nightly
(d453bdd8f). We built all four programs offline with the release profile,
including fat LTO and overflow checks. Each build ran once, concurrently
on its own three CPUs, with a fresh target directory and the compiler
wrapper disabled. Cargo shared a local package cache. Other work ran on
the host. The build numbers describe this run only.

| Phase | Default seconds | System seconds | Default peak KiB | System peak KiB |
| --- | ---: | ---: | ---: | ---: |
| Build all four tools | 749.17 | 777.19 | 7960184 | 7353912 |
| Check std | 1.99 (1.98–2.63) | 2.15 (2.15–2.16) | 104660 | 88372 |
| Replay std with both kernels | 0.28 (0.28–0.29) | 0.29 (0.29–0.29) | 24452 | 19864 |

The last two rows give median elapsed seconds (range) and the largest
peak RSS over five fresh-cache rounds on CPU 3. GNU time reports a maximum
for a process, so the build column cannot give the aggregate memory used
by all concurrent workers. The system checker used less resident memory
and took longer at the median on this workload. We found `mi_free` with
`nm` in all four default executables and in none of the four system ones.

Both CLIs accepted 1120 core inputs and rejected 1180, with matching
stdout and stderr per input. Each library check admitted 2184 declarations
across 85 modules. Each replay passed both kernels with 6361 items and
no native extensions enabled.

The two builds did produce different checked-file bytes. For example,
`std.Path.oantt` has a different seal and build identifier in the kernel
line. Keep the [cache identity rules](packaging.md) in force. In each
direction the other build's core checker rechecked all 85 modules from
round one. Both printed the same statement hash for `std.Nat.add_comm`
and reported no axioms for it.

```bash
"$d/default/target/release/antt-core" --kernel both --hashes \
    --show std.Nat.add_comm "$d/system/cache-1"
"$d/system/target/release/antt-core" --kernel both --hashes \
    --show std.Nat.add_comm "$d/default/cache-1"
```

This experiment measures ordinary host tools. It does not compare musl
bootstrap stages, cross-path binary reproducibility or other operating
systems. The default allocator remains unchanged.
