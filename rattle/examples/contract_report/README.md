# Comparing public contracts across builds

Copyright 2026 TOS Network

Both [before.rt](before.rt) and [after.rt](after.rt) verify. The second
version of `larger` always returns 255. The two remaining inequalities
allow that result even for 2 and 3. Losing the `chosen` clause matters
even though both signatures and the build verdict stay the same.

## Generate a report

From `rattle/` in a writable Linux checkout with the usual Bazel setup and
Python 3.10 or newer, run

```bash
out=$(mktemp -d)
python3 examples/contract_report/report.py "$out/builds" >"$out/report.json"
python3 -m unittest discover -s examples/contract_report
```

[report.py](report.py) builds one temporary package three times, using
the [same default proof tactic](../to_rust/proofs/Lib.antt) throughout.
The first two builds request a program verdict. The third builds the
second source again with `proved = False`. The two source hashes must
match for that last comparison. Each run needs a new results directory.
The temporary package is removed on exit. The generated rules, build
logs and successful target completion records remain under `builds/`.

The JSON gives a source digest, Bazel target and a row for each public
function per build. Each row lists its type, requirements, guarantees,
effects, implementation expression, proof status and allowed axioms.
The two change sections show only differing fields. For these inputs
the changes are

| Comparison | Function | Difference |
| --- | --- | --- |
| `revision_changes` | larger | Lost the guarantee that the result is an input. The body is now 255. |
| `revision_changes` | increment | The caller must show x < 254 instead of x < 255. The old input 254 is excluded. |
| `verification_changes` | both | The same code builds with proof skipped. Its unchecked rows have a null axiom field. |

## Interpreting the evidence

A program verdict is evidence for the selected binary under its build
rules. Each report requires Bazel success and a matching successful
target completion with a nonempty default output group. Bazel may reuse
cached actions. The report does not
claim fresh or independent proof runs for individual functions. Failed
builds and missing target completions stop the comparison. Old output
files and axiom sidecars are never used as proof receipts.

`allowed_axioms` records the binary's explicit allowlist, empty for both
verified revisions. This is a policy field, not a per-function proof
dependency trace. The [trusted base](../../docs/THREAT_MODEL.md) still
applies. The skipped build makes no proof claim.

This prototype compares the example's restricted layout by function
name and compares clauses as text. It accepts only the three reviewed
expression bodies for the effects summary. It does not analyze arbitrary
Rattle source, infer semantic equivalence, or measure how much of a
specification is adequate. See [the review question](https://github.com/anthropics/rattle/issues/355)
by @saromanov and [the contract summary proposal](https://github.com/anthropics/rattle/issues/63)
by @Armando-Puka.
