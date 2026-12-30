# Prove two calls in a separate Bazel module

Copyright 2026 TOS Network

Start in the repository's `rattle/` directory on x86-64 Linux. Follow
[Getting started](../../README.md#getting-started) for the prerequisites.
If you do not already have `build/rattle`, run `./bootstrap.sh` here first.
That builds the compiler and can take hours. The first Bazel build also
checks the logic and standard library. Later edits can reuse those results.

```sh
test -x build/rattle
cd tests/outside
bazel build //caller
bazel-bin/caller/caller
```

The program prints `253 + 2 = 255`. The [module](MODULE.bazel) resolves
`@rattle` to the checkout two directories above. If you copy this directory
elsewhere, update that path and the relative import in `.bazelrc`.

## Read the two rules together

The [library rule](bounded/BUILD.bazel) builds [two functions](bounded/src/lib.rt).
The [binary rule](caller/BUILD.bazel) names that library as a dependency.
Its [Rust-dialect caller](caller/src/main.rt) has to establish the same
preconditions as any other caller.

1. `next(n)` requires `n < 255`. It promises to return `n + 1` without
   panicking or looping forever.
2. `twice(n)` calls `next` twice. It requires `n < 254`. The first call
   therefore returns at most 254, which meets the second call's precondition.
   The two postconditions give the result `n + 2`.

The [library](bounded/proofs/Lib.antt) and [caller](caller/proofs/Lib.antt)
each ask the default tactic to prove the goals. The concrete output checks
one input. The contract on `twice` covers every allowed input.

## Reproduce a failed proof

In `bounded/src/lib.rt`, change only the precondition of `twice` from
`requires { n < 254 }` to `requires { n < 255 }`. Run `bazel build //caller`.
The build stops at the second call with a goal like this one.

```text
goal next-requires, line 18 : ⟦n < 255⟧ where n = next-first.result
```

Here `n` in the goal denotes the argument to the second call. For an
original input of 254 the first result is 255. Adding one again would
overflow a byte. Restore `requires { n < 254 }` on `twice` and repeat the
build and run commands. The build succeeds and the output is unchanged.
