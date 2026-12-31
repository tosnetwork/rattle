# Replaying the held and client selections

Copyright 2026 TOS Network

The public Lean cache and three locally compiled Mathlib modules produced different sets of private names at the same Mathlib revision. The digest in [tables.sh](../tools/port/tables.sh) protects the correspondence with the shipped library. Keep that check enabled.

This replay stops after selecting declarations. It makes no claim about either kernel accepting the selected terms. See [DETAILS.md](../DETAILS.md) for the original full checks and [report 385](https://github.com/anthropics/rattle/issues/385) for the comparison that prompted this replay.

## Inputs

[inputs.json](inputs.json) records the exact Rattle, grh-lean and Lake dependency commits, both Lake manifest digests, the two root sets by digest and their complete symmetric difference. We used Linux x86-64, Lean 4.35.0, grh-lean 72fead102 and Mathlib 56a005855. The project used a fresh cache with CI unset. From a fresh directory, with the specified Lean toolchain on PATH, set REPLAY to the absolute path of this directory.

```bash
unset CI
export MATHLIB_CACHE_DIR="$PWD/cache"
git clone https://github.com/lsernau/grh-lean
git -C grh-lean checkout 72fead102f663d5c7a407964a13dc0cf9d977207
(cd grh-lean/grh && lake exe cache get && lake build)
sha256sum -c --quiet "$REPLAY/archives.sha256"
sha256sum grh-lean/grh/{,.lake/packages/mathlib/}lake-manifest.json
```

Compare the last two digests with the files section in inputs.json. The [archive manifest](archives.sha256) lists all 9031 downloaded files under cache/. The verifier below checks for extra archives. A later download can differ even at the same commit.

## Common roots

The library selector in tables.sh writes tables/roots.txt for both [over.sh](../tools/port/over.sh) modes. All roots in each file were unique.

| Lean input | Names | Only in this set | Original digest check |
|---|---:|---:|---|
| Public cache | 582521 | 2 | Rejected |
| Three rebuilt modules | 582526 | 7 | Accepted |

For the second run we kept the original cache intact. From the Mathlib package root with the project's compiled dependencies on LEAN_PATH, we generated separate outputs under an absolute REBUILT directory.

```bash
for m in Mathlib/Algebra/Homology/BifunctorHomotopy Mathlib/Computability/PartrecCode Mathlib/RingTheory/MvPolynomial/MonomialOrder
do
    mkdir -p "$REBUILT/$(dirname "$m")"
    lean -Dpp.unicode.fun=true -DautoImplicit=false -DmaxSynthPendingDepth=3 \
        -Dweak.linter.unreachableTactic=false -Dweak.linter.unnecessarySeqFocus=false \
        -o "$REBUILT/$m.olean" -i "$REBUILT/$m.ilean" "$m.lean"
done
```

We made a separate copy of Mathlib's .lake/build/lib/lean tree using symbolic links to the originals. For those three modules only, we pointed the .olean, .olean.private, .olean.server and .ilean links at the rebuilt files. In the environment prepared by [run.sh](../tools/run.sh), we replaced the Mathlib entry in LEAN_PATH with this tree before invoking over.sh. The other packages stayed on the same paths. This experiment did not rebuild all of Mathlib.

## Selection after translation

Use separate work directories, since over.sh replaces out/. Follow the held and client branches of run.sh through over.sh, stopping before check.py. The held invocation takes no names. The client invocation needs the compiled Bridge, Converse and Final modules and the six names listed under selection.client in inputs.json.

| Mode | Draft modules | Draft declarations | Roots | Selected |
|---|---:|---:|---:|---:|
| held | 8311 | 562741 | 562741 | 562741 |
| client | 1658 | 61508 | 6 | 57964 |

With the unmodified public cache, both held and client stopped at the original digest check with exit status 2. No downstream count is available for either mode on those inputs.

Both runs used the same 582526-name table. The held selector starts from every draft. The client starts from five named theorems and Final.grh. None of the six client root triples appeared in the held root list. The two dependency closures shared 2546 exact triples. These are identities of draft entries, without any assertion that different entries have different mathematical meanings. The separate held.txt summary recorded three items outside the comparison.

Set WORKSPACE to the directory containing cache and grh-lean. Set CACHED to the work directory that stopped at the original root guard. With HELD and CLIENT pointing to the two completed translations, run these checks from this directory.

```bash
python3 verify.py "$WORKSPACE" "$CACHED/tables/roots.txt" "$HELD/tables/roots.txt"
python3 selection.py --over held "$HELD/tables/roots.txt" "$HELD/out/draft"
python3 selection.py --over client "$CLIENT/tables/roots.txt" "$CLIENT/out/draft"
python3 ../tools/test_reach.py
```

[selection.py](selection.py) calls the original checker's Run.load and Run.narrow without laying out or checking proofs. It compares both counts and SHA-256 digests. A record consists of module name, generated name and Lean name separated by tabs and terminated by LF. Records are sorted as Python strings and encoded in UTF-8. The package-qualified import regression separately checks that both spellings retain the same 47 modules and contents.
