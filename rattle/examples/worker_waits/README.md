# One join per task or one worker for a batch

Copyright 2026 TOS Network

From the Rattle module root on x86-64 Linux, run

```sh
bazel test //examples/worker_waits/...
python3 examples/worker_waits/bench.py
```

Each program checks 100 sequential answers to the same request, adding
17 to an integer. In [joins](joins/src/main.rt), each call to
[thread::join](../../library/std/src/thread.rt) starts the first closure
on a new thread, runs the second locally and waits for the first. In the
[Rust dialect example](worker/src/main.rs), one worker handles the whole
batch through two channels. At most one request is outstanding.

The worker test passes an extra argument. Before the first request, the
worker must time out on its empty input queue and acknowledge that timeout.
The parent then sends work and waits for each reply. Each reply gets two
seconds. Dropping the last sender lets the worker finish. Joining it must
yield 100, and the reply channel must report disconnection. A slow scheduler
can exceed the deadlines. A passing run alone cannot tell which thread slept
or establish progress under all schedules. On Linux, inspect one run with
`strace -f -e trace=clone,futex bazel-bin/examples/worker_waits/worker/worker probe`.

The benchmark runs the timeout probe separately, warms up both programs
and alternates their order for eight pairs. It prints elapsed nanoseconds
for each process and median milliseconds per batch, including startup and
shutdown. The timed worker omits the initial timeout. A ten-second process
limit bounds a stalled join. Dialect, synchronization and scheduling costs
all enter the comparison. The result cannot isolate thread startup cost.

## Why an empty scope can finish

[scope](../../library/std/src/thread/scoped.rt) starts its running count
at zero. Assume the closure returns normally without spawning, the caller
continues to run and the atomic operation completes. The first fetch-add
of zero in wait_for_all then observes zero and returns without waiting.
The public function remains partial. A closure that blocks or a child
that never exits needs a separate progress argument.

The worker uses the dialect's timed channel receive. It neither supplies a
timed wait for a leveled lock's Listener nor establishes a reusable Promise
contract. The join loop invariant tracks the number of completed iterations.
Runtime assertions check the replies and disconnection.
