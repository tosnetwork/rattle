#!/bin/bash
# Copyright 2026 TOS Network
# Collect the native tests for issues 26, 79 and 128.
set -euo pipefail
if [[ $(uname -s) != Darwin ]]; then
  echo "A native macOS host is required." >&2
  exit 2
fi
checks=$(cd "$(dirname "$0")" && pwd)
cd "${RATTLE:?Set RATTLE to the source checkout}"
test "$(git rev-parse HEAD)" = "$(cd "$checks" && python3.13 -B -c 'from revision import REV; print(REV)')"
test -z "$(git status --porcelain)"
repo=$PWD
out=$(mktemp -d "${TMPDIR:-/tmp}/antt-native.XXXXXXXX")
echo "$out"
export CARGO_TARGET_DIR="$out/target" ANTT_CACHE_DIR="$out/cache"
# Keep the export test's Unix socket below the Darwin sun_path limit.
TMPDIR=$(mktemp -d /tmp/antt.XXXXXXXX)
export TMPDIR
cd antt
{
  uname -a
  sw_vers
  git rev-parse HEAD
  rustc -Vv
  python3.13 -V
  python3.13 -c 'import signal; print("signal40-present" if 40 in signal.valid_signals() else "signal40-absent")'
  touch "$TMPDIR/CASE"
  if [[ -e "$TMPDIR/case" ]]; then echo case-insensitive; else echo case-sensitive; fi
  rm "$TMPDIR/CASE"
  if [[ -e /dev/full ]]; then echo device-present; else echo device-absent; fi
} | tee "$out/host.log"

run_tests() {
  local group=$1
  shift
  cargo test --locked -j4 "$@" --test-threads=1 --show-output 2>&1 | tee "$out/$group.log"
  grep -Eq '^test result: ok\. [1-9][0-9]* passed' "$out/$group.log"
}
case "${1:-all}" in
  host|cache|all) ;;
  *) exit 2 ;;
esac
if [[ ${1:-all} != cache ]]; then
  cargo build --locked --release -j4 -p antt-meter --message-format=json >"$out/meter-build.jsonl"
  python3.13 "$checks/meter_build.py" "$out/meter-build.jsonl" "$out/meter-probe"
  "$out/meter-probe" 2>"$out/meter-probe.err" | tee "$out/meter-probe.json"
  python3.13 "$checks/meter_build.py" "$out/meter-build.jsonl" "$out/meter-recovery" --missing
  "$out/meter-recovery" 2>"$out/meter-recovery.err" | tee "$out/meter-recovery.json"
  cat "$out/meter-recovery.err" >&2
  run_tests modules -p antt-elab --lib -- a_child_spelled_like_the_library_covers_it a_name_that_cannot_be_read_by_eye a_path_goes_down_behind_each_of_several_rows
  run_tests core -p antt-core --test antt_core_alone -- a_print_that_cannot_be_written_is_no_yes
  run_tests export -p antt-export --test antt_export_command --
  run_tests streams -p antt --test cli_streams_that_cannot_be_written --
  run_tests trust -p antt --test cli_cache_on_trust --
  run_tests identity -p antt --test antt_report -- a_report_names_its_build_and_the_cache_files_carry_that_stamp
  run_tests meter --release -p antt-meter --lib --
  run_tests memory --release -p antt --test cli_process_memory --
  python3.13 tools/nesting-floor/floor.py --cases 2>&1 | tee "$out/floor.log"
  python3.13 "$checks/darwin_results.py" "$out" | tee "$out/test-coverage.json"
fi
if [[ ${1:-all} == host ]]; then exit 0; fi
python3.13 "$checks/search.py" "$repo" "$out/search" --macos

for mode in regular updated; do
  case "$mode" in
    regular) flags=(-C opt-level=0) ;;
    updated) flags=(-C opt-level=1) ;;
  esac
  cargo rustc --locked -j4 -p antt --bin antt -- "${flags[@]}" >"$out/$mode.log" 2>&1
  cp "$out/target/debug/antt" "$out/$mode"
done
(cd "$checks" && python3.13 -c 'from cache import fallback, Path
import sys
fallback(Path(sys.argv[1]), Path(sys.argv[2]))' "$out/regular" "$out/noid")
python3.13 "$checks/checker_source.py" "$repo" "$out/alternate" >"$out/checker-source.log"
(
  cd "$out/alternate/antt"
  export CARGO_TARGET_DIR="$out/alternate-target"
  cargo rustc --locked -j4 -p antt --bin antt -- -C opt-level=0 >"$out/checker.log" 2>&1
  cp "$CARGO_TARGET_DIR/debug/antt" "$out/checker"
)
python3.13 "$checks/cache.py" "$repo" "$out/regular" "$out/noid" "$out/updated" "$out/identity-runs" --macos --checker "$out/checker"
