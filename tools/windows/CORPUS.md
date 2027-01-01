# Standalone x64 program comparison

Copyright 2026 TOS Network

Use only trusted sources in an isolated checkout. The runner builds and
executes programs without proofs. The Windows runner uses a disposable VM
and a small environment. The Linux runner uses bubblewrap with isolated
namespaces, a temporary filesystem, no project mount and a read-only
executable. Both give the program an empty working directory, no arguments
and EOF on standard input. Tests needing additional inputs or an external
service may fail even on their intended platform.

Use the same experimental source export for both hosts, including the
standard library changes in [the bootstrap](BOOTSTRAP.md). Run from
the exported `rattle` directory after building the appropriate native
host compiler and creating the build directory.

```powershell
python -B ../tools/windows/corpus.py build/windows-native/stage3.exe build/windows.jsonl
```

The Windows workflow runs the measurement on the corpus branch or with
the corpus input on manual dispatch. The CI step records measurements
only. It logs summaries with the prefix `RATTLE_CORPUS` without publishing
executables or program output. The comparison accepts that step's log
or the JSON lines report as input.

```sh
python3 -B ../tools/windows/corpus.py build/cross-fixed build/linux.jsonl
python3 -B ../tools/windows/compare_corpus.py build/linux.jsonl build/windows.jsonl
```

Here `build/cross-fixed` stands for a Linux-hosted build of the same
experimental compiler. Linux is needed only for collecting the reference.
The Windows workflow does not consume a Linux build artifact.

The discovery rule follows proposal 1704 at `5cb489f86`, including programs
that may require more dependencies than core and std. The runner inserts
a dual target declaration only in temporary copies without one. It keeps
explicit target restrictions. Prebuilt library interfaces, baseline
objects and O3 bodies are shared across cases on one host.

For the options, sockets and threads programs under tests/library/net,
the runner also records the first numeric OS error in the standard
debug format on stderr, if present. Only the options program records
its short stdout transcript, restricted to numbers, brackets, spaces,
line endings and booleans. These fields help diagnose differences and
do not change the comparison rules.

The comparator requires one record per discovered source and optimization
level on each target. It rejects mixed library versions, source changes
between optimization levels and compiler failures without a source
diagnostic or the known invalid entry point error. It compares the copied source tree and library
digests, exact stdout digest and length, and exit status. It reports
panic or breakpoint exit conventions separately. It returns nonzero for
any difference, rejection, missing measurement or timeout. Two rejections
do not establish equivalent behavior. The comparison does not check
stderr, filesystem effects, timing or proof correctness.
