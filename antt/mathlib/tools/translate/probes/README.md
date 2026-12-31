# Translation limits and predicate scope

Copyright 2026 TOS Network

A Lean declaration can pass the kernel and still fail to reach an AnTT kernel. Check the requested root, its dependencies and the final checker verdict. A draft or an empty `fail.tsv` alone cannot establish success.

## Four reported cases

The first three rows use [Probe.lean](Probe.lean), with new names and values based on [@arssher's report](https://github.com/anthropics/rattle/issues/218). Lean 4.35.0 accepts all seven roots. The fourth row classifies the report's large example separately.

| Case | Boundary | How to diagnose it |
|---|---|---|
| Four-byte UTF-8 literal | The proof of `fourByte` needs a conversion the translator's soft steps cannot replay. | Look for `fourByte` and `paths` in `out/fail.tsv`. Compare `viaList` with the same character and the two- and three-byte literals. All three controls pass. Inspect [must_soft](../src/paths.rs) before blaming string length. |
| Projection within a recursive mutual block | `Marker` has one constructor, but `Route` is recursive. The block fails the [structure-like test](../src/env.rs). | In `out/draft/Probe.jsonl`, `Marker-flag` uses `Marker-proj0` without a matching declaration. Check [projection generation](../src/ind.rs) and follow `markerFlag` to `Marker.flag` in `left-out.tsv`. This failure has no row in `fail.tsv`. |
| Shift count 2^64 | The conversion from a closed left shift of zero to zero fails. | Look for `hugeLeft`, `conv` and the decimal count 18446744073709551616. Compare `hugeRight`, which passes at that count. Record the operation and operands. This does not establish a general maximum numeral or a wrong numeric result. |
| Large matrix computation | Resource limit during translation. The report describes roughly 610,000-bit literals and memory reaching 40 GiB for one declaration. We did not repeat that allocation. | Record the root, stage, worker count, memory limit, measured peak and exit reason. Try one worker with an explicit budget. Treat exhaustion as no verdict. The [per-thread estimate](../../../DETAILS.md) is not an enforced cap. |

## Replay the small cases

Use Bash from `antt/mathlib/tools/translate`, with Lean 4.35.0, leanc, Cargo, Python 3, antt and antt-core on PATH. Use a fresh output directory. This uses the same dump and override steps as [run.sh](../../run.sh), with named roots instead of the GRH bridge.

```bash
set -eu
here=$PWD
work=$(mktemp -d)
echo "$work"
mkdir "$work/lean" "$work/out"
export LEAN_SYSROOT=$(lean --print-prefix)
export LEAN_PATH="$work/lean:$LEAN_SYSROOT/lib/lean"
export JOBS=2 TR_THREADS=2
cargo build --release --locked --offline --target-dir "$work/target"
cp -rL base "$work/base"
(cd lean && lean -c "$work/lean/Dump.c" Dump.lean &&
    leanc -O2 -o "$work/lean/dump" "$work/lean/Dump.c" dump.c)
(cd "$work/base" && lean -o "$work/lean/TrOv.olean" TrOv.lean)
(cd probes && lean -E hasSorry -o "$work/lean/Probe.olean" Probe.lean)
"$work/lean/dump" "$work/overrides.dump" -a TrOv
"$work/lean/dump" "$work/lean.dump" -i Probe -r fourByte -r viaList -r threeByte \
    -r twoByte -r markerFlag -r hugeLeft -r hugeRight
export TR_OV="$work/overrides.dump"
"$work/target/release/tr" run "$work/lean.dump" "$work/out" "$work/base" \
    fourByte viaList threeByte twoByte markerFlag hugeLeft hugeRight
mkdir "$work/controls"
cp -r "$work/base" "$work/out" "$work/controls/"
python3 ../check.py "$work/controls" "$here/../../.." viaList threeByte twoByte hugeRight
rc=0
python3 ../check.py "$work" "$here/../../.." fourByte viaList threeByte twoByte \
    markerFlag hugeLeft hugeRight || rc=$?
echo "combined status $rc"
cat "$work/out/fail.tsv" "$work/left-out.tsv"
```

On revision `dd1e298dd`, the control run kept 3094 declarations and each kernel checked 8161 items. The combined run exited 1 with three missing roots. Inspect the names above before interpreting that status. A resource failure or broken tool is a different outcome.

## When does Subsingleton imply IsProp?

The translated [Subsingleton](../../../src/Core/Core.antt) supplies `x ≐ y` for every pair of points. This [equality](../../../src/Base/Logic.antt) wraps the path in a proposition. To obtain a path by eliminating that truncation, establish that the path type is itself a proposition. An `IsSet` witness suffices. For coded types the library also exposes `Subsingleton.all_eq` under a `Coded` instance.

[Set.antt](Set.antt) proves the implication for sets and specializes it to Unit. [Circle.antt](Circle.antt), adapted from [@kotonagusi's example](https://github.com/anthropics/rattle/issues/1507), proves both `Subsingleton S¹` and `¬ IsProp S¹`. The truncated equalities hold, while winding distinguishes paths. A caller working over an arbitrary higher type must keep the truncated conclusion or supply the extra hypothesis. See the [trust assumptions](../../../TRUST.md).

Check each file as an isolated example from the same directory. The temporary projects reuse the existing example mounts and axiom permissions.

```bash
set -eu
for case_name in Set Circle; do
    project=$(mktemp -d)
    mkdir "$project/src"
    cp "probes/$case_name.antt" "$project/src/Lib.antt"
    python3 - "$project" <<'PY'
import json
import sys
from pathlib import Path

source = Path("../../examples/antt-project.json")
config = json.loads(source.read_text())
config["mounts"] = {k: str((source.parent / v).resolve()) for k, v in config["mounts"].items()}
(Path(sys.argv[1]) / source.name).write_text(json.dumps(config))
PY
    (cd "$project" && antt check --no-cache src)
done
```

Both examples checked without holes, with two and four declarations respectively. Both checks reported a dependency on `Prim.Axiom.lem`. This experiment does not extend the interpretation of every translated predicate to arbitrary higher types.
