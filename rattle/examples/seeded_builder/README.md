# A map with caller-supplied seeds

Copyright 2026 TOS Network

This Rust-dialect example follows [the request by @kixelated](https://github.com/anthropics/rattle/issues/1771).
Each caller moves a builder containing two words into its table. The map
owns the words. A borrowed builder initializes a fresh DefaultHasher for
each key. Keep those words and the key's equality and hashing behavior
stable while entries are present, including during growth. To change the
seed, rebuild the table and reinsert the entries.

Equal keys must hash alike under the same builder. Different keys can
hash alike, and two builders need no agreement or disagreement on a
particular key. The example deliberately writes only the low three bits
to the hasher while comparing the whole key. The fixed sample words and
this collision-heavy key are test inputs only.

## Run

From the inner `rattle/` directory with the compiler installed and AnTT
on PATH, run both checks.

```sh
bazel test --define checked=off //examples/seeded_builder:all
(cd examples/seeded_builder/model && antt check --no-cache src)
```

Two maps with the same builder type hold the same 80 keys and different
values. The test forces one map to grow, checks each retained seed and
compares the builder's results to a directly initialized hasher. It
replaces and removes entries in the first map, checks the other map and
drains it in reverse order. A second removal from the first map must
find nothing.

## Contract and scope

The separate AnTT model indexes logical slots by hash and full key. It
represents a seed by a natural number identifying one builder and treats
hashing as a pure function of that identifier and the key. For any such
function, writing a value or clearing a slot sets the next lookup result at
that key. A distinguishable key with the same hash keeps its prior value.
If another seed selects a different hash position, the write leaves that
position alone. The model requires a reflexive comparison, with explicit
negative comparisons in the two preservation lemmas.

These laws describe an abstract table. The runtime tests exercise the
Rust dialect's LooseMap wrapper. They do not prove a refinement to the
slot model, allocation behavior or the ordinary HashMap insertion contract.
In particular, `BuildHasher.starts` in
`library/third_party/rust/core/src/hash/build.rt` is still a type-level
predicate. Per-instance determinism alone cannot establish the
`IsFunction` premise in `library/std/src/collections/hash_map/map.rt`.
