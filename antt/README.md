# AnTT

Research preview. Not maintained and not accepting contributions.

Copyright 2026 Anthropic PBC<br>
Copyright 2026 TOS Network

AnTT[^1] is a proof assistant implementing predicative [Cartesian cubical type theory](https://www.cambridge.org/core/journals/mathematical-structures-in-computer-science/article/syntax-and-models-of-cartesian-cubical-type-theory/01B9E98DF997F0861E4BA13A34B72A7D). It is most directly inspired by (Cubical) [Agda](https://agda.readthedocs.io/en/latest/getting-started/what-is-agda.html) and [cooltt](https://github.com/RedPRL/cooltt). We use AnTT for the contract and proof layers of [Rattle](../rattle/README.md), our verified Rust-like systems programming language.

AnTT is designed for large-scale verification projects consisting primarily of agent-authored code. This is reflected, e.g., in the design of the implicit and instance solvers, where we favor more predictable algorithms at the cost that the user must sometimes provide additional annotations.[^2]

Features:
- **Expressive types**: AnTT supports indexed and higher inductive types and univalence with computational content. Classical axioms, such as LEM, can be opted into on a project-by-project basis.
- **Good properties**: By design, typing and definitional equality are stable under substitution and conversion. Tactics (such as `rw`, `simp`, or AnTT's linear arithmetic solver, `omega`) implement checking or synthesis rules in the sense of a bidirectional type checker. Tactics can depend on the expected type and the context, but, importantly, unlike in Lean, there is no mutable goal state. Opacity/reducibility is handled via [the _controlled unfolding_ of Gratzer et al.](https://doi.org/10.1017/S0960129525100327), which is more flexible than Lean's `opaque` declarations or Lean modules and not ad hoc like Lean's `@[irreducible]`, which is merely an elaborator hint.
- **Scale**: Type checking is parallel and cached at the declaration level, taking into account whether or not callees were unfolded. Definitions are opaque by default, so that they are not unexpectedly unfolded in such a way as to inhibit caching. On a cold run, AnTT checks [a translation of nearly all of Mathlib](mathlib/README.md) in about six minutes on 16 cores (preliminary).
- **A small kernel**: Unlike (Cubical) Agda, but like many other proof assistants, AnTT features a minimal kernel that rechecks each term produced by its elaborator.
- **Embedding**: AnTT is packaged as a Rust library. A host can add its own modules, syntax, or tactics as plugins or call out to AnTT components such as the parser, elaborator, or kernel. NB: hosts should build AnTT with `overflow-checks = true` so that wrapping arithmetic does not yield proofs of `⊥`.

## Example

Below we show the AnTT code for the type of unordered, finite collections of naturals[^3] and a function summing over such collections:

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/images/example-dark.svg">
  <img src="docs/images/example-light.svg" alt="AnTT code defining the higher inductive type `Bag` and `sum : Bag → ℕ`">
</picture>

<details>
<summary>Copy as text</summary>

```
from std.Nat use add_left_comm, zero, ℕ, ◌+◌
from std.Path use refl, ◌≡◌

infixr 5 ◌∷◌
data Bag : Type 0 where
  [] : Bag
  ◌∷◌ : ℕ → Bag → Bag
  -- A path constructor establishing that `Bag` is unordered
  swap : (x y : ℕ) (xs : Bag) → x ∷ y ∷ xs ≡ y ∷ x ∷ xs

sum : Bag → ℕ
sum [] = zero
sum (x ∷ xs) = x + sum xs
-- Goal               : sum (x ∷ y ∷ xs) ≡ sum (y ∷ x ∷ xs)
-- Goal (normal form) : x + (y + sum xs) ≡ y + (x + sum xs)
-- add_left_comm      : (n m k : ℕ) → n + (m + k) ≡ m + (n + k)
sum (swap x y xs i) = add_left_comm x y (sum xs) i

total : sum [ 7, 8, 9 ] ≡ 24
-- `sum` is opaque to the normalizer unless we ask to unfold it
unfolding sum
total = refl
```

</details>

## Getting started

You will need [rustup](https://rustup.rs/), which fetches the Rust 1.99 nightly[^4] pinned in `rust-toolchain.toml`, and a C compiler, which is used to build `mimalloc`. We have only extensively tested AnTT on x86-64 Linux and can't vouch for compilation on other targets. The build takes about 15 minutes and 9 GiB of memory.

```sh
cargo build --release -p antt -p antt-core
```

Start with [the primer](docs/primer.md). See [the index](docs/README.md) for the rest of the documentation. [The standard library](lib/README.md) is in `lib/`, `editors/` has grammars for AnTT, and `antt lsp` provides a language server. Files ported from other projects are under `third_party/` and symlinked into the correct locations, so copy folders such as `lib/` with `cp -rL`.

For the default allocator, the bootstrap substitution and a measured Linux
comparison with the system allocator, see [allocator choices](docs/allocators.md).

## Experimental native Windows checker

Start in a clean checkout on Windows x64 with Git, rustup, Visual Studio C++ Build Tools for x64, the Windows SDK and Python 3.11 or later on PATH. Use PowerShell from the repository root. The first cargo command installs the pinned nightly through rustup. Use the MSVC host toolchain.

```powershell
Push-Location antt
try {
    cargo build --locked -j 4 -p antt --bin antt
    if ($LASTEXITCODE) { throw "AnTT build failed" }
} finally { Pop-Location }
python .github/native/proofs.py antt/target/debug/antt.exe
if ($LASTEXITCODE) { throw "AnTT acceptance failed" }
```

The script checks both versions of a lemma. Omitting the required unfolding clause must reject `double-one` with `TypeMismatch`. It also checks a cold and a warm project load and compares the reported executable identity with the SHA-256 of the local binary. The test uses only local fixtures. Libraries that rely on symbolic links need a checkout with working links.

Use a trusted, stable installation path and private cache (see [packaging](docs/packaging.md)). Use `--no-cache` for independent checking. The Windows port uses conservative arena sizing. The process watcher samples the Windows working set. The Unix terminal and allocator failure hooks are unavailable on this host. This checks AnTT proofs only. See the [roadmap](../ROADMAP.md) for the separate work on the Rattle compiler and verified Windows targets.

## Batch normal forms for bootstrap

The Windows ARM64 bootstrap proposal groups generated values from one
surface module. To use that mode with the checker on any supported host,
give `nf --whole` the file followed by the declaration names in order.

```sh
antt nf --whole Lib.antt result_2 result_1 result_2
```

This form checks the module once and prints each full normal form in
sequence, including repeats. Use names of declarations in the file or
their full kernel names. A single-name query can also resolve names by
elaborating them in the module context. The batch form does not perform
that extra lookup. Core text and `--shared` still require one name.

A failed request can leave the answers to earlier requests on stdout.
Check the exit status before using or caching **any** output. The
command adds no separators beyond the ordinary single-answer output.

## Standalone Linux checker

From a clean checkout on x86-64 Linux with rustup, GNU coreutils and Bash, run the following from the repository root. Use a fresh absolute Cargo home without configuration overrides. The first build needs network access.

```sh
set -eu
git rev-parse HEAD
CARGO_HOME=$(mktemp -d)
export CARGO_HOME
./rattle/bootstrap/antt.sh
(cd rattle/build/cargo/release && sha256sum --check SHA256SUMS)
(cd antt && ../rattle/build/cargo/release/antt check --no-cache docs/primer/src/Toy.antt)
```

Repeat in another checkout of the same revision with a separate Cargo home and compare both SHA256SUMS files. The script uses the nightly-2026-08-15 toolchain in antt/rust-toolchain.toml, its x86_64-unknown-linux-musl target and a copy of antt/Cargo.lock. The stage 0 build substitutes rattle/bootstrap/image/for-antt for mimalloc, reads flags from rattle/bazel/rust.bzl and links with rust-lld through the bootstrap wrapper. It checks the resolved registry sources and checksums against the original lock. It reserves antt/target/for-antt for a link to the allocator. Run it separately from a bootstrap in the same tree because they share build/cargo.

Matching digests test reproducibility under these inputs. Correctness still depends on the build host, toolchain, dependencies, allocator and checker. The example bypasses the trusted cache. See the trusted base below.

## Trusted base

This repository contains a fast AnTT kernel and a slow AnTT kernel, the latter of which was verified via [Aeneas](https://github.com/AeneasVerif/aeneas)[^5] (an interesting project would be to bootstrap, writing the fast AnTT kernel in Rattle). `antt check` trusts the fast kernel, the serializer and other code that pass terms to it, any cache from previous runs, any enabled native extensions, the third-party crates `libc`, `num-bigint`, and `mimalloc`, and the Rust toolchain. It also trusts that the elaborator and any plugins transform your source into the intended statement. As a final check for an important theorem, you can recheck it with a fresh cache and the slow kernel:

```sh
export ANTT_CACHE_DIR=$(mktemp -d)
antt check src
antt-core --show NAME $ANTT_CACHE_DIR
```

Here `NAME` is the fully qualified name of a definition, such as `std.Nat.add_comm`. `antt-core` rechecks the core terms that `antt check` wrote, using the slow kernel by default, and prints the elaborated form of the transitive closure of `NAME`'s type, so that you can check it against the intended statement. Note that:
- `antt-core` does not read the project file, so any native extensions and axioms that the project uses must be passed to it via `--allow-native-ext` and `--allow-axioms`. See [the reference](docs/core-checker.md).
- We intentionally do not pass `--interfaces` or `--recheck-links` to `antt` above, since doing so pulls in so-called interface files (as used by Rattle's Bazel integration) that act as another sort of cache.

See [the overview](docs/overview.md) for a more detailed description of the trusted base and a comparison with other proof assistants.

[^1]: Pronounced "ant".
[^2]: That said, AnTT does support interactive editing via holes, as one would expect from Agda.
[^3]: For simplicity, `Bag` is not set-truncated here, so it is not quite the type of finite multisets one would expect.
[^4]: Stable would probably work too, since we don't use any nightly features, but we tested AnTT on nightly.
[^5]: For the slow kernel, we have proven that the axiom-free definitions that its rules accept, as translated to Lean, have a model, so that they include no proof of false. The proof does not cover the code around those rules. See [this page](docs/kernel/proved.md) for an exact statement. We have not published the proof itself.

<!-- Modified by TOS Network in 2026. -->
