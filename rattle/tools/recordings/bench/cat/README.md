# cat

Copyright 2026 Anthropic PBC<br>
Copyright 2026 TOS Network

<!-- Modified by TOS Network in 2026. -->

This program copies standard input to standard output. It exercises the recording
workflow from [the upstream example](https://github.com/anthropics/rattle/pull/391)
by @Jayman391. It takes no file operands or options.

## Reproduce the comparison

Use Linux x86-64 with GNU coreutils, Python 3.10 or newer, strace and a working
Rattle build. Run these commands from the directory containing this README.

```sh
set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
python3 ../../recordings.py convert runs/empty.strace runs/full.strace runs/small.strace --keep read:0,write:1 --output "$tmp/Runs.antt"
cmp proofs/Runs.antt "$tmp/Runs.antt"
bazel test //tools/recordings:recordings_test :cat_test :cat.baseline_test :cat.o3_test :cat.o3_crates_test
python3 ../../compare_cat.py "$(bazel info bazel-bin)/tools/recordings/bench/cat/cat"
sh ../must_not_build.sh
```

The first comparison binds the proof inputs to the saved traces, including their
hashes. The Python script runs both executables with fresh synthetic inputs and
compares each with the saved calls in order, including descriptor, requested size,
payload, result or errno, and exit status. It checks pipe output independently.
It reports counts of discarded events and stderr bytes without comparing them.
A different read size or call boundary fails this exact comparison even if the
output bytes agree. The final check changes one byte of the recorded write and
requires the proof checker to reject that run in Evidence.antt.

## Unseen inputs

For the Rattle implementation, the contract requires the bytes written to be a
prefix of the bytes read after each call, with at most 131072 bytes outstanding.
Success requires EOF, no failed transfers and identical input and output. Exit 1
requires a failed final transfer. These properties apply under the modeled I/O
assumptions even for inputs absent from the recordings. They give no termination
guarantee for a blocking or infinite stream. They do not imply the same sequence
of system calls, buffering or diagnostics as GNU cat on other inputs.

## The binary recorded

GNU coreutils `cat` 8.32, x86-64, from Ubuntu 22.04.3, recorded natively with `strace` 5.16 on Linux under WSL2.

## The runs

`runs/record.sh` makes three recordings, `empty.strace`, `small.strace` and `full.strace`. Input comes from a pipe in each, and output goes to a pipe in the first two.

- `empty`: empty input
- `small`: the input `hello` and a newline
- `full`: the input `hi`, with output to `/dev/full`, so the write fails with ENOSPC and `cat` exits 1

The recordings are in `runs/`, and `proofs/Runs.antt` is converted from them; its header has their SHA-256.

## The filter

`--keep read:0,write:1`. Every other call is dropped, and each recording's header counts them by name.

## Not covered

The recordings and contract have the following limits.

- The error message. In `full` the original writes `cat: write error: No space left on device` to descriptor 2, in four `write` calls that the filter drops (the header's `full dropped: … write 4`). The Rattle program writes nothing there.
- Closed output. None of these runs closes standard output before launching the program.
- Copying between regular files. Newer coreutils may copy with `copy_file_range`, which `recordings.py` cannot convert, and no such run was recorded.
- The bound itself. The spec's `buffer = 131072` is taken from the size argument of the recorded reads. No recording is longer than a few bytes, so none shows a read that fills the buffer.

## Local comparison

On Linux x86-64 with GNU coreutils 8.32 and strace 5.16, the saved and fresh
runs agreed on every retained call and exit status for both executables.

| Input and output | Retained calls in order | Exit |
|---|---|---|
| Empty pipe to pipe | read EOF | 0 |
| `hello\n` to pipe | read six bytes, write those six bytes, read EOF | 0 |
| `hi` to /dev/full | read two bytes, write those two bytes fails with ENOSPC | 1 |

The last run produced 51 bytes on stderr for GNU cat and none for the Rattle
program. The filter discards those writes. A comparison that includes stderr
would fail.
