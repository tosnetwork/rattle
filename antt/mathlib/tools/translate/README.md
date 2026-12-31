# The translator

Copyright 2026 Anthropic PBC<br>
Copyright 2026 TOS Network

<!-- Modified by TOS Network in 2026. -->

It reads a dump of compiled Lean declarations and writes AnTT source, one module for each Lean module, with every argument written out.
The aim is exactness: where Lean's kernel accepts a term, AnTT accepts its translation. No proof here is trusted: a fault in one makes AnTT refuse.
What a statement means does rest on `base/`, which stands for constants of Lean and Mathlib by hand; "Known names" says how that is held to them.

See [translation limits and predicate scope](probes/README.md) for named examples, diagnostics and controls.

## The encoding

- **Propositions.** `Prop` is `Ω`, and the proofs of `p` are `El p`. Any two of them convert, by η for records, functions and the empty type. A proposition as a value is built from codes (`Allᵖ`, `Andᵖ`, `Eqᵖ`, …), so the translation commutes with substitution.
- **Types.** A type comes with a code, `Coded α`, an embedding into iterative sets. `Type u` as a value is the record `U` of a type and its code, which is a set. So equations of types, choice and quotients work at every level. A signature takes `α` and its code as two arguments. At the end, the codes that a declaration doesn't use are dropped.
- **Levels** stay polymorphic. A constant over `Sort u` serves at `Prop` too, with `El p` for the type, where that gives the same conversions; else it gets a copy. A theorem named on the command line gets the copies that it needs at `Prop` even if nothing uses them, and `check.py` wants a proof of each: `claim@u` is `claim` where `u` is 0. With no names, or with `--all`, a theorem is checked at `Prop` only where something uses it there.
- **Statements** of theorems have AnTT's own `→`, `≡`, `×`, `↔`, truncated `Σ` and `∨` where Lean's text has the connective at the outside, `p → ⊥` for `¬ p`, and a record at each predicate. A proof that a record holds or a definition takes has `→` and `×` over `El`, so that any two still convert. The translator writes the steps between these and `El`. Statements are Lean's up to conversion: instances and operations are respelled, but for an equation or equivalence whose sides would fall together, and a proposition that Lean reaches through a field may come in AnTT's own form.
- **Inductive types** become `record` and `data`, with recursors over `elim`. An inductive predicate is the least predicate closed under its constructors.

## What AnTT must be told

A kernel replays each comparison that AnTT will meet, on Lean's terms, and leaves a trace.

- **Unfolding.** Definitions in AnTT are shut unless opened. All become `abbrev` but those that Lean marks irreducible and that no signature or `abbrev` needs, which are named on a declaration's `unfolding` line where its trace has them. A theorem with no such line is an `abbrev` too, since that is less for AnTT's kernel to read. Lean's `opaque` constants stay shut. So do the final theorems, which keep all their codes: those named on the command line, and `Bridge.model`. With names, only what they need is written; with none, all is.
- **Steps that AnTT lacks.** A cast along `a = a` computes in AnTT only between equal closed values, and `Acc.rec` doesn't compute. There the translator builds a path along the replay and casts the proof.
- **Large numerals.** `Nat.add` and its kin have Lean's clauses, which run in unary. Where Lean computes on large numerals, the translator makes twins of the functions on the way, over AnTT's native arithmetic, each with a proof that it equals the original, and computes there. A definition whose name ends in `_cert` gets its body over twins, so it doesn't convert with Lean's body. `changed.tsv` lists these (80 for GRH), and the bodies rewritten to need no cast.

## What AnTT's kernel reads

AnTT's kernel reads and types each declaration on its own, so the text is shaped to give it little to do twice.

- **Lets.** A term that occurs several times is bound by a `let`, which states the type at which the term is most often used. A `let` is left out where its type is more than twice as large as what it saves.
- **Statement and proof.** Where a theorem is an `abbrev`, both begin with the same binders and lets, which the kernel then types once. For that, all theorems but the final ones have explicit binders. Proofs that take long stay shut, so that nothing waits for them.
- **Closed terms** that many declarations repeat get a name, `closed-…`, after the last declaration that they mention.

## Known names

`base/NAMES.tsv` and some passes find a constant by its name. If a project has its own `VAdd`, that isn't Mathlib's, and a theorem about it must not be read as one about Mathlib's.
So `base/MARKS.tsv` has a SHA-256 mark for each known name, and the translator stops before anything else if the dump declares one of them differently. A mark covers the constant's kind, type and value, and the marks of all constants in these; for a theorem, only its type. Names of binders and of level parameters don't count.

- **It refuses your project's own constant:** rename that, or put it in a namespace.
- **It refuses Lean's or Mathlib's own constant:** your version of these isn't the one that the base was written for. The base may still fit: `run.sh base` compares its types, once `run.sh marks` has renewed the table. A change of a definition's value needs a look by hand, since the types don't show it.
- **You add a row to `NAMES.tsv`, or a name to a pass:** do the same. `cargo test` fails for a row that has no mark.

For named roots, keep `out/asked.tsv` with the drafts. Its columns are the requested Lean name, the display label and the translated name. A check of a subset includes every listed specialization of each selected root. Regenerate old standalone drafts before checking named roots. The library overlay has a separate translation path. A standalone request with more than ten potentially zero levels on one root is refused to bound the number of copies.

`tests/run.sh WORK` checks small Lean files, without Mathlib: what is false must be refused, for the reason given there, and what is true must pass.

## The files

| file | what it does |
|---|---|
| `lean/Dump.lean`, `env.rs` | write and read the dump |
| `term.rs`, `kernel.rs`, `big.rs` | Lean's terms, inference and conversion with a trace |
| `marks.rs`, `lean/Known.lean` | hold the known names to Lean's and Mathlib's constants |
| `level.rs`, `items.rs` | levels, copies at `Prop`, and the closure of what is to be translated |
| `sig.rs`, `decl.rs`, `tr.rs`, `ind.rs` | signatures, declarations, terms, inductive types |
| `paths.rs`, `twin.rs`, `decast.rs` | casts, twins, and bodies rewritten so that they need no cast |
| `spell.rs` | one spelling of instances, coercions and abbreviations, and case analyses in place |
| `lines.rs`, `cases.rs`, `wrap.rs`, `split.rs` | shorter proofs, and large proofs cut into lemmas |
| `prune.rs` | after all is translated: unused codes go, and a proof that Lean took out of a definition (`_proof_1`) goes back if it has one use |
| `stated.rs`, `closed.rs` | the types that lets state, and names for closed terms that many declarations repeat |
| `out.rs`, `print.rs`, `names.rs` | AnTT's terms, their text with shared parts under `let`, and names |
| `run.rs`, `sigs.rs` | the passes, and the check of the base against Lean's types |
| `base/` | the table of constants that the base stands for, their marks, other proofs of a few lemmas, and the declarations that get casts |

`base/NAMES.tsv` has a row for each part of a Lean constant that the base has by hand. The columns: Lean's name; the levels at which the row serves (`generic`, or `0` for each level that is zero and `_` for the others); the part (`main`, `coded` for its code, `form` for its record in statements, `fields` for its labels, and `K`, `iota`, `native` for the lemmas behind steps that AnTT lacks); the AnTT name, module and binders, where `+` adds a type's code; `N` if its proofs have AnTT's own types and `E` if they are `El`; and how it unfolds.

The output doesn't depend on the number of threads, unless a declaration meets the limit of ten minutes.
