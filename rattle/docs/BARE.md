# Why a program without `std` still needs Linux

Copyright 2026 TOS Network

[`bare`](../tests/programs/bare/src/main.rt) uses the per-thread bump allocator,
boxes the number 5 and returns the value in the box. Its contract says
`ensures { result ≡ 5 }`. If the verified executable reaches a normal exit in
the model, the exit status must be 5. The allocator choice leaves the Linux
startup and system call assumptions in place.

## Observe the status

After [building the compiler](../README.md#building-from-source), run from `rattle/`
on x86-64 Linux with AVX2.

```sh
bazel test --define checked=off --jobs=4 --nocache_test_results \
  //tests/programs/bare:bare_test \
  //tests/programs/bare:bare.baseline_test \
  //tests/programs/bare:bare_interpreter_test
```

The [test declaration](../tests/programs/bare/BUILD.bazel) sets `status = 5`.
The [test rules](../tests/defs.bzl) compare that value with the process status
for the default and baseline executables and with the MIR interpreter's result.
The two native logs recorded `exited with 5` and the interpreter logged
`returned 5`. Bazel itself returned zero because the comparisons succeeded.
The command requests a local logic check in place of the release's prechecked
logic. Bazel may still reuse build actions.

Two controls separate the contract from the test expectation. We ran them
one at a time on revision `73007efe3`, using Bazel 9.3.1 and a compiler whose
logic matched the checkout. To repeat them in a scratch checkout, rerun the
command after each edit and restore the original file before the next edit.

| Single edit | What we observed |
| --- | --- |
| Change only `result ≡ 5` to `result ≡ 6` in `src/main.rt` | Both native builds stopped at the unproved return obligation. The interpreter test still passed. |
| Change only `status = 5` to `status = 6` in `BUILD.bazel` | The builds succeeded and all three tests failed their comparisons. |
| Restore both files | All three tests passed. |

## Follow the claim to the process

1. [`MayEndAs`](../logic/guarantees/src/Guarantee.antt) connects a returned
   MIR byte to the claim's status and system call trace. The separate exit
   case uses the low eight bits of the exit argument. For this program the
   postcondition fixes the status independently of the trace.
2. [`IsBuiltFrom.meets`](../compiler/backend/codegen/specs/Program.antt)
   takes an `IsVerified` proof for the MIR and gives `MeetsClaim` for the
   emitted file. The sibling field `is_compiled` takes a closure proof and
   gives [`IsCompiledFrom`](../compiler/backend/refinement/linux/specs/Executable.antt).
   Its target is x86-64 with `linux_calls`. The entry function has no
   generic parameters or arguments and returns a byte.
3. [`MeetsClaim.runs`](../compiler/backend/refinement/linux/specs/Claim.antt)
   requires a host and initial process satisfying `IsHost` and `IsStart`
   for the launch. It gives `RunsWell` for the Linux model with the chosen
   kernel allocator. This allocator is distinct from the program's `PerThread`.
4. At any reachable state, `RunsWell.keeps` gives `KeepsClaim` for the
   snapshot. Supply `seen.status ≡ exited code` to its `ensures` field.
   The resulting claim requires `code ≡ 5`. This inference needs no
   scheduling fairness.

The exit premise matters. A killed process or a run that exhausts stack or
heap need never show that exit. The separate `RunsWell.ends` field uses a
totality claim, fair scheduling, return assumptions for specified calls
and eventual stability of the count of calls marked finite. It rules out
running forever under those hypotheses. It cannot supply the premise that
the program exited normally. See the [model assumptions](../compiler/backend/refinement/README.md)
and [trusted components](THREAT_MODEL.md).

## What a freestanding target would have to supply

| Boundary | Required model and proof |
| --- | --- |
| Boot | Specify reset state, image placement, initial registers, stack and thread-local storage. Prove the startup code establishes the entry conditions. |
| Memory | Define physical page ownership, mappings, permissions, allocation failure and isolation. Show that the allocator and page-table updates preserve those rules. |
| Devices | Give memory-mapped I/O, interrupts and DMA explicit effects. Account for device writes while the CPU executes. |
| Scheduling | Define preemption, context switches and wakeups. Prove that saved state is restored and state which fairness assumptions support progress. |

A different processor also needs instruction semantics, a calling convention
and a backend refinement proof for that architecture. Running `bare` on Linux
exercises none of those replacements.
