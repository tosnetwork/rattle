# Check a dated Rattle test result offline

Copyright 2026 TOS Network

For a checklist entry, supply the compiler's test manifest, the runner's
standard output, the complete test name and the date claimed for the run.
This applies [@THEMANnt's exact-name and calendar checks](https://github.com/anthropics/rattle/pull/1594)
to the TOS runner. Using the compiler's list avoids guessing from source
text whether a helper is a test.

From the rattle directory with a built compiler, Bazel 9.3.1 and Python 3.10
or later, run the following commands. Use the date of your own run.

```sh
bazel test --define checked=off --nocache_test_results //tests/runner/stack:stack_test
manifest=bazel-bin/tests/runner/stack/stack.tests.test-list
log=bazel-testlogs/tests/runner/stack/stack_test/test.log
report=$(mktemp)
sed '1,3d' "$log" > "$report"
python3 tools/checklist/evidence.py "$manifest" "$report" stack::joins_threads "$(date -u +%F)"
rm "$report"
python3 -m unittest discover -s tools/checklist
```

The example strips the three Bazel header lines for this target. For other
targets supply the unmodified stdout of [run_tests.sh](../../bazel/run_tests.sh)
without Bazel headers or stderr. Keep the manifest and output from the same
run. Use trusted artifacts. The checker cannot establish their provenance
or verify when the test ran.

The tool exits zero only for an exact, non-ignored name and a complete
passing report in manifest order. The compiler can also list tests expected
to panic. The runner judges those expectations. A final manifest line without
a newline counts, just as it does in our runner. The report must include
its final newline. A partial name, a helper such as `stack::twice`, a stale
count or an impossible date such as `2026-02-29` exits with a diagnostic.
The date must round-trip as YYYY-MM-DD.

This is a local check for Rattle artifacts. It installs no workflow and
does not interpret source files or import a project-wide YAML checklist.
