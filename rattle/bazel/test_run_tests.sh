#!/bin/bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

# Exercise the manifest reader directly with the exit codes from harness/protocol.rt.
set -eu
runner=$(dirname "$0")/run_tests.sh
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
cat > "$tmp/harness" <<'EOF'
#!/bin/bash
case $1 in
  a) exit 50 ;;
  b) exit 51 ;;
  *) exit 52 ;;
esac
EOF
printf '#!/bin/bash\nexit 50\n' > "$tmp/io"
chmod +x "$tmp/harness" "$tmp/io"

check() {
  local status=0
  printf '%s' "$1" > "$tmp/list"
  bash "$runner" "$tmp/harness" "$tmp/io" "$tmp/list" > "$tmp/out" || status=$?
  printf '%s\n' "$3" > "$tmp/expected"
  diff -u "$tmp/expected" "$tmp/out"
  if [[ $status != "$2" ]]; then
    echo "Expected exit $2, got $status" >&2
    exit 1
  fi
}

for end in $'\n' ''; do
  check $'a first\nb last'"$end" 1 $'ok      first\nFAILED  last: returned an error\n1 passed, 1 failed'
  check "a only$end" 0 $'ok      only\n1 passed, 0 failed'
  check "c fallback$end" 0 $'ok      fallback\n1 passed, 0 failed'
  check "b skipped ignored$end" 0 $'ignored skipped\n0 passed, 0 failed'
done
check '' 1 'there are no tests'
