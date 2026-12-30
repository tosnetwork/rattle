#!/bin/sh
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
# Run with sh test-unpack.sh. No network, Lean installation or build required.
set -eu
common=$(cd "$(dirname "$0")" && pwd)/common.sh
tmp=$(mktemp -d /tmp/unpack.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
mkdir -p "$tmp/bin" "$tmp/x86-run" "$tmp/examples/downloads" "$tmp/examples/demo"
REAL_AR="$(command -v ar)"
export REAL_AR
cd "$tmp/examples/demo"
printf 'payload\n' > expected
tar --zstd -cf data.tar.zst expected
"$REAL_AR" rcs ../downloads/sample.deb data.tar.zst
sha256sum ../downloads/sample.deb > packages

# Deliver a complete stream so that tar succeeds even when ar exits with an error.
cat > "$tmp/bin/ar" <<'EOF'
#!/bin/sh
"$REAL_AR" "$@" || exit 1
if [ "${AR_STATUS:-0}" = interrupt ]; then
  kill -TERM "$PPID"
  exit 1
fi
exit "${AR_STATUS:-0}"
EOF
printf '#!/bin/sh\nexit 0\n' > "$tmp/bin/lake"
printf '#!/bin/sh\nexit 1\n' > "$tmp/bin/curl"
chmod +x "$tmp/bin/"*
export PATH="$tmp/bin:$PATH"

extract() (
  . "$common"
  unpack
)
export AR_STATUS=17
if extract; then
  test ! -e work/root/unpacked || echo "Published marker after ar failure" >&2
  echo "Ignored ar failure" >&2
  exit 1
fi
test ! -e work/root/unpacked
test -z "$(find work -name 'package.*' -print)"
AR_STATUS=interrupt
if extract; then echo "Ignored interruption" >&2; exit 1; fi
test ! -e work/root/unpacked
test -z "$(find work -name 'package.*' -print)"
unset AR_STATUS
# A valid ar container with a bad member must also fail.
printf 'broken\n' > data.tar.zst
"$REAL_AR" rcs ../downloads/bad.deb data.tar.zst
sha256sum ../downloads/bad.deb > packages
if extract; then echo "Ignored tar failure" >&2; exit 1; fi
test ! -e work/root/unpacked
test -z "$(find work -name 'package.*' -print)"

printf 'broken\n' > ../downloads/bad.tar
sha256sum ../downloads/bad.tar > packages
if extract; then echo "Ignored plain tar failure" >&2; exit 1; fi
test ! -e work/root/unpacked

printf 'ordinary\n' > plain
tar -cf ../downloads/plain.tar plain
sha256sum ../downloads/plain.tar ../downloads/sample.deb > packages
extract
cmp plain work/root/plain
cmp expected work/root/expected
cmp packages work/root/unpacked
test -z "$(find work -name 'package.*' -print)"
echo 'Unpack retry passed.'
