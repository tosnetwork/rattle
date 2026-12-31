# Fallible growth and zero-filled bytes

Copyright 2026 TOS Network

[The allocation request](https://github.com/anthropics/rattle/issues/1770)
asks which operations can recover from a refusal. This test starts with
one operation for each collection. It uses the existing rationed allocator
in [refused.rt](refused.rt).

| Operation | Success | Capacity overflow or allocation refusal |
|---|---|---|
| HashMap.try_reserve(n) | Room for n more entries, existing entries preserved | Error, prior keys and values still readable |
| VecDeque.try_reserve(n) | Room for n more elements, prior order preserved | Error, prior length and order preserved |
| try_zeroed_bytes(n) in this test | A new vector of n zero bytes | Error, no partially initialized vector escapes |

Reserve before moving a new value into the collection. If reservation
fails, the caller still owns that value. The map and queue tests retry
with allocation enabled, then disable it again for a single insertion.
The tests make no promise about an unchanged buffer address.

The byte constructor reserves exactly once for a positive length and
uses push_within_capacity. It initializes every byte explicitly. It is a
test helper with different memory-touch behavior from Vec::zeroed, which
can use lazily backed pages. This example does not introduce a generic
Vec::try_zeroed or establish a no-abort proof for other callers.

From the inner `rattle/` directory run

```sh
bazel test --define checked=off --nocache_test_results \
  //tests/library/collections:refused_test \
  //tests/library/collections:refused.baseline_test
```

A request for usize::MAX must return an error without reaching the
allocator. A representable growth request with no allowance must reach
it and record one refusal. The zero-length vector also succeeds with
no allowance. The live allocation count returns to its starting value
after the collections are dropped. Both tests use an unproved allocator.
