# Two natural-number proofs in AnTT and Lean

Copyright 2026 TOS Network

[Proposal 38](https://github.com/anthropics/rattle/pull/38) by
@drakestapleton puts AnTT arithmetic examples alongside a transaction
ledger replay. They check different statements on different processors.
The ledger turns off a Boolean switch. Neither that theorem nor the time
to verify its archive measures how long it takes to prove an arithmetic
bound. We have no local Evidentia measurement.

Here the two inputs are [AnTT](Paired.antt.in) and [Lean](Paired.lean)
versions of the same statements from
[OmegaExamples.antt](../../../lib/native/src/OmegaExamples.antt).

* For natural numbers p and n, if p ≤ n × 8 then ⌊(p + 7) / 8⌋ ≤ n.
* For natural numbers a and b, 2 × a = 2 × b + 1 implies false.

Both use unbounded naturals, floor division by a positive constant and
`omega`. Neither theorem needs an application-specific axiom. Replacing 7
by 8 in the first bound gives a counterexample at p = n = 0. The runner
requires both tools to exit 1 with the corresponding tactic diagnostic.

## Repeat the run

On Linux, put Lean 4.37.1 and its matching `leanchecker` on PATH. Use
GNU coreutils, GNU time, Bash and the pinned Rust nightly. From `antt/`
in a clean checkout, choose an allowed CPU and a new directory outside
the repository. Save stdout along with the results.

```bash
set -eo pipefail
git rev-parse HEAD
cargo build --release --locked -p antt -p antt-core
export PATH="$PWD/target/release:$PATH"
results=$(mktemp -d)
taskset -c 3 bash bench/cross/omega/run.sh "$results/runs" | tee "$results/log"
```

[run.sh](run.sh) records binary and source hashes, the Lean version and
five rounds in alternating tool order. Each command gets a fresh process
and a 60 second wall limit with five seconds until forced termination.
Each round starts with no local proof artifacts. The OS page cache and
installed Lean imports persist. No additional memory limit was imposed.
Each directory retains standard output, errors, elapsed seconds, maximum
RSS in KiB, exit status and SHA-256 hashes of the proof artifacts.

## What each phase measures

| Phase | AnTT | Lean |
| --- | --- | --- |
| Build proofs | Check the source root with one worker and emit the paired module and std.Path | Elaborate with one worker, print axiom dependencies and write Paired.olean |
| Replay | Run the proved kernel on the two modules and show both named statements | Replay Paired into an environment with its imports loaded |
| Evaluate | Normalize `rounded` with the cache populated | Load Paired and run [Evaluate.lean](Evaluate.lean) |

Both front ends check as they generate proofs. Their build times include
that work. Subtracting replay time would give no meaningful measure of
proof search. Checking the AnTT source **file** alone can leave only
the import in the cache. Checking `src` and requesting both names during
replay makes an omitted theorem a failure.

AnTT uses a cubical path for equality. Its replay enables the native Nat
extension and reports no axioms for either theorem. This trusts the
extension's answers. Lean uses propositional equality and reports
`propext`, `Classical.choice` and `Quot.sound` for both proofs. Its replay
trusts imported declarations. The evaluation commands both print 8 for
⌊(57 + 7) / 8⌋. They include loading and printing, and Lean also elaborates
its entry point. Neither evaluation runs a proof or measures raw division
throughput. These differences preclude a speedup claim.

## Local measurements

On 2026-12-31 we used CPU 3 of a Xeon Platinum 8455C on x86-64 Linux.
Another release build shared the machine on CPUs 4–11. AnTT came from
361cadef9 with rustc 1.99.0-nightly (d453bdd8f). Lean 4.37.1 came from
6be762c4573d467cf3159beda61a8e74cc269a36. The inputs below identify the
benchmark separately from the tool builds. Both negative controls exited
1 and all 30 measured commands exited 0. AnTT replay read 167 items in
two modules, including six that used native answers.

GNU time reports hundredths of a second. An equal minimum and maximum
means no variation was visible at that resolution.

| Phase | Median seconds | Min–max seconds | Highest RSS (KiB) |
| --- | ---: | ---: | ---: |
| antt-build | 0.10 | 0.10–0.10 | 52224 |
| antt-replay | 0.05 | 0.05–0.05 | 16896 |
| antt-eval | 0.03 | 0.03–0.03 | 44544 |
| lean-build | 0.15 | 0.14–0.15 | 332728 |
| lean-replay | 0.22 | 0.21–0.22 | 289480 |
| lean-eval | 0.11 | 0.11–0.12 | 306516 |

SHA-256 digests of the tools, inputs and resulting modules follow. Each
module had the same digest in all five rounds on this host.

```text
3499eb0960776b300f8bb233767f058a3e1c1a7f1952384b5709f1efabf2ff2e antt
ec6faf2f1b08aecdaa06ce6a3396cb01f551719b9a860c729486ff0b9a796271 antt-core
d42bdbe506509e88ecadfef183c0df6f55ddb4dd0c7a9933cb224000c0688490 lean
437c52be453b0bd769f2c9f852f4a8f1668888a8e7c50b063722e534c5993dd0 leanchecker
d68c7020b1f5c8de5fa142cbca567c61b26b38acd02def07889232ce0a7691e6 Paired.antt.in
9db161e787505438c2ca21eda8de4d61e318dec6541292b1549b4119897e112e Paired.lean
7034236a36d72d773d56f43eff22d0efbf00806e899a34b68827699b53595d21 Evaluate.lean
a69469cd226c73cb010ed726e5d28f1bd607faa14c2e85778d86d9c2d7e369e3 Path.antt
e7c0c9d563d096e0d001d009bdb2eccad86a727be21b6a0eee9128bfcf4668c4 Paired.olean
83223617fd0eb42c33003adc49a89ddb4acca5fdff807a79a1ccae90595d181b paired.oantt
98ec961d9950da3bee1297ac7872c1fa3a8eeabd91fe6b40e4429f975f13029c std.Path.oantt
```
