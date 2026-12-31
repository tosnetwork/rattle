# Observing stack exhaustion from the parent

Copyright 2026 TOS Network

Run this test from `rattle/` on x86-64 Linux with Python 3.

```sh
bazel test --define checked=off --nocache_test_results //tests/config/stack_signal:stack_signal_test
```

The [Rust dialect program](src/main.rs) adds a value after each recursive call.
The [parent](observe.py) gives each child a 1 MiB stack, a 512 MiB address space,
CPU limits of two seconds soft and three seconds hard, and five seconds of wall
time. It disables core dumps. Both the development and O3 binaries are unproved.

At depth 8 each binary prints `started` and `9` and exits successfully. At depth
1,000,000 we observed `started`, then `SIGTRAP` with empty standard error. We
also ran the recursive example from [report 68](https://github.com/anthropics/rattle/issues/68)
under the same limits. Both builds printed `before` and stopped with the same
signal and empty standard error.

Python reports a child killed by this signal as `-signal.SIGTRAP` on Linux.
A shell can report 133 for both that signal and an ordinary exit with code 133.
The regression checks the direct child's termination to distinguish them.

## What can a diagnostic say?

The [runtime](../../../compiler/backend/runtime/src/lib.rt) emits `int3` for
the overflow trap, followed by `ud2` in case a debugger resumes execution.
The [reference](../../../docs/REFERENCE.md#a-panic-aborts) distinguishes
this path from a panic. The [CLI](../../../compiler/cli/src/arguments.rt)
also lists exhausted generic table space as a cause of the same signal.
A parent can report “child stopped with SIGTRAP” on its own stack. It cannot
deduce stack exhaustion from that signal alone.

An ordinary error-reporting call could need another frame on the exhausted
stack. Even a fixed message written without a call would need an available
descriptor, could block or fail, and would introduce a system call into the
observable trace. A reliable in-process design would need a separate resource
budget and an account of those effects in the runtime proof. The test keeps
the existing silent trap and observes it from outside the child.
