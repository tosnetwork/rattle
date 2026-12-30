#!/bin/bash
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

# Run the shell driver in a scratch tree. No Cargo, compiler or AnTT is involved.
set -euo pipefail
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp "$(dirname "$0")/../bootstrap.sh" "$work/"
cd "$work"
mkdir -p bootstrap/mounts build/stage1
printf '#!/bin/bash\nexit 0\n' > bootstrap/mounts/generate.sh
chmod +x bootstrap/mounts/generate.sh
cat > bootstrap/steps.sh <<'EOF'
bootstrap_job_limit() { :; }
build_antt() { touch started; }
generate_sources() { :; }
compile_with_antt() { :; }
compile() { "$1" > seed; }
compile_with_prover() { [[ $fault != stage2 ]]; }
build_image() { image=dummy; }
optimize() { :; }
link() {
  printf '#!/bin/bash\necho new\n' > "$2/$3"
  if [[ $fault == mismatch && $2 == build/stage5 ]]; then
    echo '# different' >> "$2/$3"
  fi
}
install() {
  if [[ $fault == install ]]; then
    touch attempted-install
    echo partial > "$2"
    return 1
  fi
  command install "$@"
}
EOF

printf '#!/bin/bash\necho old\n' > build/rattle
chmod +x build/rattle
cp build/rattle build/stage1/seed
ln -s build/stage1/seed indirect
touch nonexec
chmod -x nonexec
export fault=stage2
expect() {
  local status=0 expected=$1
  shift
  bash bootstrap.sh "$@" > log 2>&1 || status=$?
  if [[ $status != "$expected" ]]; then
    cat log >&2
    echo "Expected $expected, got $status for $*" >&2
    exit 1
  fi
  if compgen -G 'build/.rattle.*' > /dev/null; then exit 1; fi
}
expect 2 build/rattle extra
expect 2 missing
expect 2 nonexec
expect 2 build
expect 2 ''
expect 2 indirect
cp build/rattle build/stage2
expect 2 build/stage2
[[ -x build/stage2 ]]
expect 0 --help
mv build/rattle saved
ln -s stage1/seed build/rattle
expect 2
[[ $(build/rattle) == old ]]
# Even when the final target is outside the stages, an intermediate link can disappear.
mv build/stage1/seed build/safe
ln -s ../safe build/stage1/seed
expect 2
[[ $(build/rattle) == old ]]
mv -fT saved build/rattle
[[ ! -e started && -f build/stage1/seed ]]
for fault in stage2 mismatch install; do
  expect 1
  case $fault in
    stage2) grep -qx 'Stage 2' log ;;
    mismatch) grep -q 'stage4/rattle' log ;;
    install) [[ -f attempted-install ]] ;;
  esac
  [[ -f started && $(build/rattle) == old ]]
  rm started
done
fault=none
expect 0 build/rattle
[[ $(cat seed) == old && $(build/rattle) == new ]]
cmp build/stage5/rattle build/rattle
