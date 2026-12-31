# When a vector method hides a local policy

Copyright 2026 TOS Network

This is a portability test and a proposed warning for the Rust dialect,
following [the report by @saromanov](https://github.com/anthropics/rattle/issues/335).
The compiler does not yet emit this warning.

All four vectors start with one byte and room for two. The local trait
refuses a second byte. Rattle's inherent method can append it. The program
ignores each Result so that only the final length exposes the selection.

| Call in source order | Rattle | rustc 1.94.1 |
|---|---:|---:|
| `dot.try_push(9u8)` | 2 | 1 |
| `AtMostOne::try_push(&mut named, 9u8)` | 1 | 1 |
| `<Vec<u8> as AtMostOne>::try_push(&mut qualified, 9u8)` | 1 | 1 |
| `Vec::try_push(&mut by_type, 9u8)` | 2 | 1 |

The type name alone does not enforce portable selection. On the tested
rustc the trait supplies that method even for the fourth call. Qualify
with the trait when enforcing the one-item policy. A successful proof of
one program cannot establish that another compiler selects the same body.

From the inner `rattle/` directory, compare the same source on Linux.

```sh
bazel test --define checked=off //examples/method_selection:all
out=$(mktemp -d)
rustc --version
rustc --edition=2021 -O examples/method_selection/src/main.rs -o "$out/example"
"$out/example"
```

The Bazel tests check Rattle's output in expected.txt. Record the rustc
version with its output because available inherent methods can change.

## Proposed opt-in diagnostic

For the first call only, underline the method name and show both choices.

```text
warning: Vec::try_push hides the in-scope AtMostOne::try_push
  help: to enforce the local limit, use AtMostOne::try_push(&mut dot, 9u8)
  help: to select the vector method in Rattle, use Vec::try_push(&mut dot, 9u8)
```

At `compiler/typeck/src/checker/methods/probing.rt:120–156`, a successful
inherent probe skips the ordinary in-scope trait loop. A name match there
alone cannot justify this warning. Use the following decision procedure.

1. After final method selection, consider only successful dot calls in
   Rust-dialect source. Initially allow only the definition of Vec's
   inherent try_push in `library/third_party/rust/alloc/src/vec/editing.rt`.
   Compare definition identity so an unrelated type's try_push stays quiet.
2. At the winning dereference depth and receiver adjustment, probe visible
   user trait candidates in isolated inference state. Require the same
   borrow mode, satisfiable bounds and a type-correct call with the actual
   arguments and expected result. Discard all probe changes and diagnostics.
3. Warn once at the source call only if exactly one such trait alternative
   is confirmed. Skip unresolved, ambiguous or rejected calls. Offer a
   qualified replacement only when its path resolves and the receiver
   expression can be preserved without evaluating it twice.

The three path calls are intentional controls and should stay quiet. Also
skip absent imports, wrong element types, incompatible borrows, unmet
bounds and methods found only after additional dereferences. With the
option disabled there should be no extra search. The diagnostic must
leave dispatch, MIR and proof obligations unchanged.
