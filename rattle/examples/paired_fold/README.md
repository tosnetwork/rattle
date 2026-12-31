# Two reductions in one pass

Copyright 2026 TOS Network

`paired_fold` sends each item to the left reducer and then to the right one.
The iterator advances once per item. Use references for items that cannot
be copied. The result is the initial state for the next batch.

The example counts bytes and sums their values. It compares every prefix of
an eight-byte input with separate traversals. For each prefix it tries every
split, including empty batches, both by resuming and by adding the two
independent results.
The stream check visits five rows once each and filters out zero. It feeds
3, 7, 3, 2 to two order-sensitive reducers, starting at 0 and 1. Their
updates are ten times the first state plus the item and twice the second
state plus the item. The expected pair is (3732, 76).

From the Rattle Bazel module root, run the example with

```sh
bazel test --define checked=off //examples/paired_fold:all
```

With the AnTT executable on PATH, check the mathematical model separately.

```sh
(cd examples/paired_fold/model && antt check --no-cache src)
```

The model proves that two pure reducers over a finite list give the same
results together and separately. Resuming from the first batch works for
arbitrary pure reducers. Adding independently computed results requires
more structure, proved here for counting and summing natural numbers.

The mathematical proof does not cover the executable. In particular, the
example's integer arithmetic needs to fit in `usize` and `u64`, and two
closures sharing mutable state can observe a different call order in
separate traversals.
