# Translating a pure byte comparison to Rust

Copyright 2026 TOS Network

Compare the [Rattle source](src/main.rt) with the [handwritten Rust translation](rust/main.rs).
The function `larger` takes two `u8` values by value. Its result must be at least
as large as each input and equal to one of them. The last condition matters.
Returning 255 unconditionally would satisfy both lower bounds.

## Translation rule

Keep the function signature, primitive unsigned comparison, `if` expression
and branch values. For equal inputs either branch yields the same byte.
Move `#[total]` and the three `ensures` clauses into Rust comments for review.
The target declaration belongs to the Rattle crate. The output loop is a test
driver in each language, outside the translated function.

This exercise covers a nonrecursive function over two bytes with no side
effects. It excludes arithmetic with possible overflow, ownership transfers
of non-copy types, borrowing, pointers, shared state, generics, traits,
macros, external calls, panics and I/O inside the function.

## Compare every input

After [building Rattle](../../README.md#building-from-source), run from `rattle/`
with Rust and Python 3 installed. Use a fresh temporary directory for the outputs.

```sh
set -eu
out=$(mktemp -d)
bazel build --define checked=off //examples/to_rust:to_rust
rustc --edition=2021 -O examples/to_rust/rust/main.rs -o "$out/rust"
bazel-bin/examples/to_rust/to_rust >"$out/rattle.txt"
"$out/rust" >"$out/rust.txt"
python3 examples/to_rust/check.py "$out/rattle.txt" "$out/rust.txt"
```

The drivers print one decimal result per line, with `a` in the outer loop and
`b` in the inner loop. The [checker](check.py) compares each file separately to
Python's `max(a, b)` for all 65,536 ordered pairs. It rejects a missing row or
any extra output. A successful check prints `Both programs matched all 65536 ordered pairs.`

## What transfers?

Rattle checks the source contract against MIR and builds the program with
a verdict. The [backend theorem](../../compiler/backend/refinement/README.md)
has specific target and process assumptions. Rust treats the contract as
comments. Changing `<` to `>` in a scratch copy of the Rust file still compiles,
but the checker reports the first mismatch at `(0, 1)`. The corresponding
Rattle change leaves an unproved return obligation.

The comparison covers the returned bytes observed through these drivers.
A proof for the Rust artifact would also need a semantics for the Rust source,
a proof that the translation preserves the contract and an argument connecting
that source to the executable produced by the Rust toolchain. The comparison
does not establish resource bounds or termination on other machines.

For a [contract change report](../contract_report/README.md), see what
happens when a later version drops the requirement to return one of the
inputs. The new implementation can return 255 even for 2 and 3.
