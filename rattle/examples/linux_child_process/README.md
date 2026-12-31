# A synchronous child process on Linux

Copyright 2026 TOS Network

This example adapts the [synchronous prototype by @Marxist-Leninist](https://github.com/anthropics/rattle/pull/263)
at 451e9e186. Run from this directory on x86-64 Linux with the built
compiler, glibc 2.34 or newer, a C compiler, /proc and GNU timeout.
The temporary filesystem must allow execution.

```sh
RATTLE_BIN="$PWD/../../build/rattle" bash test.sh
```

The script builds a private fixture and an **unproved** Rattle program.
Only run the example with that fixture. The process runs with the parent's
identity, directory and access to standard streams. An empty environment
and closing file descriptors above 2 do not isolate it from the host.

## Contract to evaluate

The parent validates an absolute path and up to 31 literal arguments. Each
string has at most 4095 UTF-8 bytes and no embedded NUL. The parent owns the
terminated strings and pointer array until the bridge returns. Invalid input
returns InvalidInput before any spawn attempt. Allocation can still fail.

The bridge builds file actions, calls posix_spawn with an empty environment
and destroys the actions on every path after initialization. A launch error
reports errno. Successful launch gives the bridge exclusive responsibility
for one child. It waits for that PID, retries interruptions and distinguishes
ordinary exit (including 127) from signal termination. A wait error reports
errno and does not certify collection. The caller must leave SIGCHLD at its
default, avoid automatic reaping and have no competing waiter.

[demo.rt](demo.rt) checks the argument limits, literal values, environment
and descriptor handling, exit 23, exit 127, SIGTERM, a missing path and a
non-executable file. After each call a test-only waitpid probe must return
ECHILD. It can consume another child's status, so use it only in this
isolated test process. The script bounds the demo at ten seconds with a
two-second kill grace period. The operation itself can wait indefinitely.

## Where the parent proof stops

The [foreign-call rules](../../compiler/backend/abi/ffi/README.md) require
a single return into the parent. The bridge gives the child no continuation
in Rattle. A contract for the parent would have to expose the launch,
descriptor actions, possible blocking, observation of status and ownership
of the wait. The C ABI, libc, kernel and signal setup remain assumptions.
Child computation, I/O, descendants and termination lie outside the parent
proof. The fixture assumes SIGTERM is unblocked and has its default action.
The bridge leaves inherited signal state alone, including ignored SIGPIPE.
A general library would need an explicit signal policy.

The larger proposal also offers polling and cancellation. Those operations
need a live handle, rules for races with exit and a duty to reap after any
termination request. This example keeps the PID inside one call and gives
the caller no cancellation or time guarantee.
