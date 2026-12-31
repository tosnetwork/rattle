# Will a library upgrade preserve a caller's proof?

Copyright 2026 TOS Network

An unchanged type can hide a breaking change. These versions all export
a total function `f : ℕ → ℕ`. [Old](Old.antt) accepts x < 100 and promises
a result y ≥ x. [Client](Client.antt) uses that promise at 75 without
looking at the implementation of f.

From `antt/`, build both checkers on Linux and run the example with Bash
and GNU sed. Give the runner a new output directory.

```bash
cargo build --release --locked -p antt -p antt-core
export PATH="$PWD/target/release:$PATH"
out=$(mktemp -d)
bash docs/upgrades/run.sh "$out/cases"
```

[The runner](run.sh) installs the two versions as separate modules in a
scratch project with the native Nat extension. Each version supplies
`accepts`, `promises`, `f` and a proof `sound` connecting f to the contract.
[Api](Api.antt) imports those predicates directly. It tries to prove

1. **Inputs** — for every x, Old.accepts x implies New.accepts x.
2. **Outputs** — for every x and y, Old.accepts x and New.promises x y
   imply Old.promises x y.

The adapter applies the first proof to the caller's evidence, passes the
result to New.sound and uses the second proof to recover the old guarantee.
AnTT checks the same client source in each project. The proved kernel
replays the successful projects with `--show trial.Client.at75`. Compare
the two `src/Client.antt` files and inspect `check.log` and `replay.log`.
The imports use stable names and each cache starts empty. This demonstrates
source reuse with an adapter. It establishes no identity between compiled
declarations from separate builds.

| Project | New requirement and promise | Result |
| --- | --- | --- |
| Baseline | x < 100 and x ≤ y | Compatible with itself |
| [Wider](Wider.antt) | x < 200 and x < y | Compatible even though f now returns x + 1 |
| [Narrow](Narrow.antt) | x < 50 and x ≤ y | Breaks inputs at 75 |
| [Weaker](Weaker.antt) | x < 100 and x ≤ y + 1 | Breaks outputs at x = 1 and y = 0 |
| [Opaque](Opaque.antt) | Same as Old with the promise closed to the tactic | Inconclusive |
| Opened | Same file, adapter explicitly unfolds New.promises | Compatible |

A tactic refusal alone cannot establish incompatibility. For a failed
implication the runner tries one fixed witness in a separate project.
It reports a break only after the proved kernel rechecks the witness
by name. [LostInput](LostInput.antt) proves that the old contract accepts
75 and the new one excludes it. It also proves that callers restricted
to digits still get the original guarantee. [LostOutput](LostOutput.antt)
exhibits an allowed result that violates the old bound. The actual Weaker
implementation still returns x. A caller relying only on the contract
cannot assume that implementation detail.

In Opaque, `omega` can suggest the same pair (1, 0) after skipping the
closed premise. The witness cannot be proved. Opening the definition in
the adapter proves the implication instead. A successful run checks all
six expected outcomes. Unexpected tool errors stop the run.

This is a fixed example using explicit predicates, inspired by
[question 90](https://github.com/anthropics/rattle/issues/90) by @saromanov
and the [two-obligation approach](https://github.com/Zdgsd/rattle-pm/commit/cce6f6b84aec655c53b796c485f4676255563c80)
discussed there. It assumes pure, total functions on natural numbers.
It does not parse arbitrary Rattle releases, check machine arithmetic,
model effects or prove conformance to an external specification.
