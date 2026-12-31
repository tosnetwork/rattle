# Checking two foreign boundaries

Copyright 2026 TOS Network

Run these commands from this directory on x86-64 Linux with Python 3, a C11
compiler and AnTT on PATH. The Bazel step needs the [Rattle build](../../../README.md).

```sh
python3 check.py
antt check --no-cache src
(cd ../../.. && bazel test //tests/ffi/two_words:all //tests/ffi/wide_results:all)
```

## Compare declarations before calling C

[check.py](check.py) pins the Rattle source spelling (with whitespace folded)
and asks the C compiler to check the same types with C11 static assertions.
It covers the two-word callback and its caller, then the Make callback type
and the make function for all eight byte-array sizes. On this target u64
maps to uint64_t, i32 to int32_t and u8 to uint8_t. The C compiler also checks
the field types, offsets, size and alignment of each result.

The script reverses the two fields in a copy of Pair and narrows the seventh
Make argument to uint32_t in a copy of wide.c. Both must fail the named
assertions. Neither copy runs. Run the Bazel programs to exercise the actual
adapters with the original declarations, including the change in return
convention between 56 and 57 bytes.

This fixture check depends on the source spelling. Review both sides if a
declaration changes. It cannot parse arbitrary Rattle, inspect linked symbols
or establish register placement. We trust the target ABI, C compiler, linked
definitions, stack and thread setup, callback lifetimes and the absence of
unwinding across C calls.

## Carry ghost state outside an opaque handle

The [Rust imports](../../../compiler/antt/src/facade.rt) expose an opaque
Path, a constructor and a mutable push. In [the model](src/Lib.antt), Handle
is an owned Path at one instant. A push returns the next value of that same
owner. The proof alone sees the list of names through segments. No list,
identity token or extra argument crosses the ABI.

The [implementation](../../../compiler/antt-facade/src/project.rs) derives
Default over a shared vector and uses Arc::make_mut before copying a name.
For normal returns we assume the initial list is empty and each push appends
exactly its input, preserving prior names. Given these two equations, AnTT
checks that pushing s then t yields exactly [s, t]. Reverse the final pair
in the statement of two to see the proof fail. The checker ignores the
copyright metadata in the project file.

The foreign side must respect the Rust layout and calling convention, valid
string borrows, exclusive mutation, value lifetime and destruction. An abort
produces no new state. The equations are explicit hypotheses, stronger than
the existing safety and termination clauses. This separate proof neither
verifies the Rust implementation nor adds Model support to extern types.
