# A request budget for growing vectors

Copyright 2026 TOS Network

For [the Vec allocation question](https://github.com/anthropics/rattle/issues/1469),
charge the full new byte size of each allocation or reallocation that
the vector requests from its allocator. Releasing a buffer gives no
credit. For example, growing an eight-byte allocation to sixteen costs
24 bytes in total. The final capacity accounts for only 16.

## Client bound

Consider a client starting with an empty, zero-capacity vector and
making successful reserve or push calls without shrinking. Let L bound
each requested length (current length plus additional elements), S be
the element size in bytes and F be the initial growth floor in elements.
Then the model bounds the sum of requests by **2 × max(2L, F) × S bytes**.

[Lib.antt](src/Lib.antt) proves the bound by induction over Trace. Each
step records capacity and cumulative requested slots. With enough room
the client pays nothing. Otherwise it requests the largest of the needed
length, twice the current capacity and F. A push into a full vector
uses the same rule because doubling covers one more at positive capacity
and the floor covers the first element.

* The cumulative slot count stays at most twice the current capacity.
  On growth, doubling ensures the new request covers the entire prior sum.
* Growth requires the previous capacity to be below the needed length,
  so the new capacity is at most max(2L, F).
* Multiplying by S gives the client bound. Zero-sized elements cost
  zero bytes even if the allocator sees an actual call.

The floor is 8 for one-byte elements, 4 for other sizes up to 1024 bytes
and 1 above that. See `library/third_party/rust/alloc/src/vec/editing.rt`
lines 56–76 and `buffer.rt` lines 199–232 and 267–282. The model assumes
representable successful growth. It excludes failed attempts, exact
reservation, shrinking and allocations internal to the allocator. It
does not bound peak live bytes, resident memory or physical page use.

## Compare the model and implementation

| Witness | Requests in bytes | Final slots before cleanup | Total bytes |
|---|---|---:|---:|
| byte_trace, reserve and push | 8, 16 | 16 | 24 |
| unit_trace, reserve and push | 0 | 4 | 0 |
| word_trace, five u64 pushes | 32, 64 | 8 | 96 |

The three witnesses instantiate the model. Independently,
[no_room.rt](../no_room.rt) checks capacities and its allocator prints
the old and new sizes for comparison with [no_room.stdout](../no_room.stdout).
The allocator is unproved. The traces test the match to the model on
these inputs. A general refinement proof connecting Vec's implementation
to Trace would still be needed to derive the bound from its public contracts.

From the inner `rattle/` directory with AnTT on PATH, run

```sh
(cd tests/library/vec/budget && antt check --no-cache src)
bazel test --define checked=off --nocache_test_results \
  //tests/library/vec:no_room_test \
  //tests/library/vec:no_room.baseline_test \
  //tests/library/vec:no_room_interpreter_test
```
