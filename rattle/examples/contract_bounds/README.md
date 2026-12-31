# When an incorrect result passes verification

Copyright 2026 TOS Network

[answer](src/main.rt) promises 42. Its two preconditions admit exactly one
argument, 100. The program exports the function without calling it, so
there is no caller whose proof will fail if we exclude that argument.

| Preconditions | Return | Proof | Input check |
| --- | ---: | --- | --- |
| 100 ≤ x and x < 101 | 42 | Passes | x = 100 |
| 100 ≤ x and x < 101 | 0 | Fails at the return | x = 100 |
| 100 ≤ x and x < 100 | 0 | Passes | Empty domain |

In the last row, the proof is sound. The postcondition only applies when
both requirements hold. A caller would have to prove an impossibility.
To review a change, check that a relevant input remains admissible and
that the contract excludes a wrong result on that input.

## Try the three versions

From `rattle/` with Python 3, Bash, GNU sed and the usual Rattle build
environment, run

```sh
python3 examples/contract_bounds/bounds.py examples/contract_bounds/src/main.rt
python3 -m unittest discover -s examples/contract_bounds
bash examples/contract_bounds/mutate.sh
```

[The mutation test](mutate.sh) creates a temporary Bazel package under
`examples/` and builds all three versions with proof checking. For the
second row it requires the unsolved return goal with 0 in place of 42.
For the third it requires the empty-domain diagnostic and a successful
proof. It deletes the temporary package on exit.

## Diagnostic scope

[bounds.py](bounds.py) is a separate review aid for this example. Give it
compiler-valid source. It starts each parameter at the inclusive u32
limits, intersects its bounds and keeps the source of each endpoint.
A lower endpoint above an upper endpoint rules out every call. Otherwise
the tuple of lower endpoints witnesses the conjunction.

The prototype reads the layout of this one-file example. It supports a
single public total function, comma-space separated u32 parameters,
a constant result and an empty main. Each `requires` line compares one
parameter with an unsigned decimal literal of up to ten digits using
`<` or `≤` in either direction. Names use lowercase ASCII letters, digits
and underscores and begin with a letter. Blank lines and whole-line
`//` comments are ignored. It returns 0 with a witness, 1 for a conflict
with both sources, or 2 when it cannot analyze the file. It does not check
the postcondition or replace the language parser.

Based on [the empty-domain example](https://github.com/anthropics/rattle/issues/1664)
by @saromanov and [the review questions](https://github.com/anthropics/rattle/pull/388)
by @laubeing-droid.
