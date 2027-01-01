# Replaying the five O3 changes

Copyright 2026 TOS Network

This experiment asks what changes when one optimization is applied to the same compiler tree. The starting revision is `3237c1496bb7566637d2bacf51c67d8c984d4e56`. Each comparison uses exactly one merge's first-parent diff. All arms have the same harness edits. The unproved drivers run only inside Bazel's Linux sandbox.

The shipped 24-program corpus, the 20-executable O3 runner and the small bank program come directly from that revision. The targeted inputs below are reconstructions of the workload families in [#110](https://github.com/tosnetwork/rattle/issues/110). The original authors did not provide enough input data to identify every byte of the reported benchmarks. Equal item counts, line counts or timings cannot establish identity. This suite measures the fork on a public set of fixed inputs. It makes no claim to reproduce the original speedups.

| Change | Merge | Input and independent check |
|---|---|---|
| Emitter | 558b944a8 | 13, 8,206 and 65,536 items. Compare complete image dumps for the small, ordinary and three large branch shapes. |
| Enum layout | 2088dd32b | 4 and 2,048 synthetic tags plus 509 keycodes, 131 errno values and 101 EtherTypes. Compare size, alignment, offset, niche width, start and count with a circular gap calculation. |
| Adjacent loads | 352ab7bd7 | 17 IR dumps including 63, 64 and 65 words, shifted rows and breaks in width, base, index and displacement. Compare every serialized field with the baseline digest. |
| Switch | 194183045 | 8, 256, 512, 2,048 and 131,072 cases, with and without a defined default. Check exact images separately for each arm. Run the generated functions on every defined key and four families of misses where the default is defined. |
| Spill slots | 73007efe3 | 96 to 65,536 occupants including 2,047 and 2,048, and a two-register-file case. Check each slot and both end counters against the known interval overlap pattern. |

## Reproduce on Linux x86-64

Use a full Git clone with the merge history, Bazel 9.3.1, Python 3.11 or later, GCC, GNU assembler, a readable /proc and working Linux namespaces. Use a compiler bootstrapped from the starting revision as described in [the build guide](../../rattle/README.md). The reference seed has SHA-256 `f33002fbf311d44a0c1d4df229dbcbed5bdb06e401a992fb12f615fdc35747e0`. A newer seed can reject the repeated inline attribute in the old source.

Set SEED to that executable and OUT to a new absolute directory outside the checkout. Choose two allowed CPUs on different physical cores. The higher CPU number runs the workload. The lower runs the memory observer. From the repository root run

```bash
set -eu
tool=tools/o3-replay
(cd "$tool" && python3 -B -m unittest discover)
python3 -B "$tool/build.py" "$OUT" "$SEED"
taskset -c 6,7 python3 -B "$tool/programs.py" "$OUT"
taskset -c 6,7 python3 -B "$tool/replay.py" "$OUT" "$OUT/pairs.jsonl"
python3 -B "$tool/report.py" "$OUT/pairs.jsonl"
```

REPLAY_CACHE optionally names an absolute Bazel disk cache. REPLAY_GUARD optionally names a Bash wrapper invoked with the command true before cloning, each build and each sandbox invocation. A refusal stops the run. Keep build.json, the build logs and the JSON lines. The output directory also contains a disposable clone, binaries and a Bazel output base. Build and replay on the same host. The scripts never install a compiler into the source checkout.

The build exposes three allocator modules in the disposable clone and adds a diagnostic CLI without profile training. Both sides compile bank and seven libraries from source with one thread, O3 and no fallback. The relative source prefix is fixed because it appears in the executable. Every bank build must match the baseline SHA-256 and run with the checked-in output. Every corpus run checks the complete output and the diagnostic stream including the 49 declines and checksum.

The original O3 runner is a separate behavior check for the adjacent-load change. In both arms it must compile 1,808 functions, decline 28 and generate exactly the same 20 executables as the recorded baseline. Each executable runs in a sandbox. Check stdout and exit status against the original golden files, including SIGTRAP, SIGILL and SIGTRAP for the three intentional traps. Compare stderr across both arms.

### Input provenance

The switch key axes, bias and threshold come from the shifted threshold bank in a3a659391. The C check enumerates bits independently and calls the generated x86 function through entry.S. The spill fixture specifies its own live intervals. The load cases vary length, offset and the middle load independently. Equal total IR line counts do not uniquely identify the original twelve inputs.

The protocol values are 1 through 6,142 in steps of three. The three Linux lists freeze sorted distinct numeric definitions from the Linux 6.8.0-163 UAPI headers input-event-codes.h (KEY_ except KEY_MAX), errno-base.h and errno.h (E), and if_ether.h (ETH_P_). No local header files enter the build. The emitter uses the original test module's write routine with explicit slot counts. Its small and regular arguments select 1 and 8,192 slots. The large trap, function and routine shapes use 65,522, 65,520 and 65,520 slots.

The expected file records SHA-256 values for the original IR text and emitter dumps, raw switch bodies from each implementation, and the shipped program images. The bank image uses the relative prefix tree. A digest mismatch requires inspection of the changed bytes before updating any reference.

## Interpret the evidence

Each of 43 targeted cases and 10 end-to-end comparisons has eight alternating timing pairs followed by four separate memory pairs. Timing covers the child process including startup and output. Each row uses the same inner iteration count for both arms. The ratio is the median of baseline time divided by candidate time within each pair. Values above one favor the candidate. Very short processes can be dominated by launch cost. No speed threshold is a correctness test.

RSS is the largest observed smaps_rollup reading in KiB, a lower bound. The observer polls continuously for the first 32 readings and then sleeps one millisecond between polls. A missing reading excludes the whole pair. The report refuses any case with no usable memory pair. A reduction in requested bytes need not reduce RSS. For example the emitter reserves 15 instead of 80 bytes per item plus one margin item. At 65,536 items this saves 4,259,905 requested bytes. Only pages actually touched need become resident.

The report checks the full case set, order within each pair, timing and sampling fields, and output hashes. It rejects truncated runs. Full switch and emitter dumps are checked before timing to avoid charging one arm for printing a larger image. The switch oracle also executes each checked body in the sandbox. The load fixture prints the first IR per process and requires successful simplification on every iteration.

## Production proofs

Use a separate clean checkout of the integrated compiler with a matching compiler executable. From its rattle directory run the following focused checks. The measurement CLI cannot establish proof coverage. Inspect the build event and execution logs to distinguish actual executions, test XML generation and cache reuse.

```bash
o=//compiler/backend/codegen/optimizing
p=$o/passes
bazel --batch test --define checked=off --jobs=4 --nocache_test_results \
  --strategy=TestRunner=linux-sandbox \
  --build_event_json_file="$OUT/events.jsonl" --execution_log_json_file="$OUT/actions.json" \
  //compiler/backend/abi/layout:layout_test \
  //compiler/backend/abi/layout/tests:layout_tests_test \
  //compiler/backend/abi/layout/tests:layout_tests_run \
  "$o/emit:o3_emit_test" "$o/emit/tests:o3_emit_tests_test" \
  "$o/emit/tests/stack:o3_emit_stack_tests_test" \
  "$p/alloc:register_alloc_test" "$p/alloc/tests:alloc_tests_test" \
  "$p/expand:expand_test" "$p/expand/tests/shifted_threshold_bank:shifted_threshold_bank_test" \
  "$p/simplify:simplify_test" "$p/simplify/tests/..."
```
