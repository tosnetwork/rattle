#!/bin/bash
# Copyright 2026 Anthropic PBC
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
# Modified by TOS Network in 2026.

# Checks that no step but the verdict writes an executable, unless it is given --unproved.
set -euo pipefail

rattle=$(realpath -s "$RATTLE")
core=$(realpath -s "$(dirname "$0")/../../library/core/src/lib.rt")
mkdir -p "$1"
cd "$1"

# step STEP CRATE ARGUMENT...
step() {
    "$rattle" "$1" --crate-name "$2" --library-crates core --output "$2.$1" "${@:3}"
}

# refuses MESSAGE STEP ARGUMENT...
refuses() {
    ! step "$2" app "${@:3}" 2> errors && grep -qF "$1" errors || { echo "$2 should say: $1"; cat errors; exit 1; }
    [[ ! -e app.$2 ]]
}

# needs_flag STEP ARGUMENT...
needs_flag() {
    refuses 'needs `--unproved`' "$@"
    step "$1" app --unproved "${@:2}"
    [[ -x app.$1 ]]
}

echo 'fn main() -> u8 { 7 }' > app.rt
step interface core "$core"
step codegen-interface core "$core"
step object core --baseline "$core"
step object app --baseline --interface core.interface --codegen-interface core.codegen-interface app.rt

needs_flag build "core=$core" app=app.rt,core
needs_flag link {core,app}.object

# Only the build says which crates are the library's.
echo '#[lang = "prelude"] mod prelude {}' > prelude.rt
refuses 'only a crate in `--library-crates`' interface prelude.rt
rm app.build
for name in core os access heap global alloc std; do
    refuses 'only a crate in `--library-crates`' build --unproved --library-crates other "$name=app.rt" app=app.rt,$name
    refuses 'only a crate in `--library-crates`' interface --library-crates other --crate-name $name app.rt
done

# The flag can't skip a verdict.
refuses 'takes `--unproved`' verdict --unproved

# No verdict rests on what an earlier build left in memory.
refuses 'needs `--unproved`' build --incremental
refuses 'takes `--incremental`' verdict --incremental

# The usage is no error, if it is asked for.
"$rattle" --help 2> errors | grep -q '^usage'
[[ ! -s errors ]]

# An option that would do nothing is refused.
for option in --sliced '--axiom Prim.Axiom.lem' '--interface core.interface' '--antt Lib.antt=x'; do
    refuses "doesn't take" build --unproved $option "core=$core" app=app.rt,core
done
for option in '--feature ap/x' '--env ap/X=1' '--no-debug-assertions ap' '--edition ap/2021'; do
    refuses "isn't a crate of this build" build --unproved $option "core=$core" app=app.rt,core
done
refuses "expected CRATE/YEAR" build --unproved --edition app/2016 "core=$core" app=app.rt,core

# Before 2024 the guard outlasts the variable that it borrows.
cat > late.rs << 'END'
struct Guard<'a>(&'a u8);
impl Drop for Guard<'_> {
    fn drop(&mut self) {}
}
fn main() -> u8 {
    let variable = 7;
    *Guard(&variable).0
}
END
refuses "doesn't live long enough" build --unproved --edition app/2021 "core=$core" app=late.rs,core
step build late --unproved --edition late/2024 "core=$core" late=late.rs,core

for name in '' _ 1a self crate super extern; do
    refuses 'crate' build --unproved "core=$core" "$name=app.rt,core" app=app.rt,core
done

# An output that names another file of the step is left alone.
cp core.codegen-interface core.rtc
refuses 'would overwrite' interface --codegen-interface core.rtc --codegen-output core.rtc app.rt
refuses 'would overwrite' logic --logic-hashes core.rtc --output core.rtc
refuses 'both outputs' interface --codegen-output core.rtc --output core.rtc app.rt
refuses 'both outputs' bodies --export-output app.rtg --output app.rtg app.rt
refuses 'would overwrite' bodies --interface app.rtg --export-output app.rtg app.rt
rm app.object
refuses 'would overwrite' object -O3 --profile core.rtc --output core.rtc app.rt
cmp core.rtc core.codegen-interface

# The AnTT and logic inputs count too, even when their paths have no `.antt` to give them away.
refuses 'would overwrite' theorem --spec app=specfile --output specfile app.rt
refuses 'would overwrite' theorem --antt app=proofsfile --output proofsfile app.rt
refuses 'would overwrite' logic --logic-hashes hashes --logic app=logdir --output logdir
refuses 'would overwrite' theorem --checked-logic checkeddir --output checkeddir app.rt
refuses 'would overwrite' verdict --image app.image --axiom axiomfile --output axiomfile app.rt

# The first crate with an error is the one that is reported, on any number of threads.
echo 'pub fn f() -> u8 { in_a_body }' > a.rt
echo 'pub fn g() -> InAnInterface { 2 }' > b.rt
echo 'mod missing;' > c.rt
for threads in 1 4; do
    refuses 'in_a_body' build --unproved --threads $threads "core=$core" a=a.rt,core b=b.rt,core c=c.rt,core app=app.rt,core,a,b,c
    refuses 'InAnInterface' build --unproved --threads $threads "core=$core" b=b.rt,core c=c.rt,core a=a.rt,core app=app.rt,core,a,b,c
done

# Names that are not spelled alike still name the same file.
refuses 'would overwrite' object -O3 --profile ./core.rtc --output core.rtc app.rt
refuses 'would overwrite' object -O3 --profile "$PWD/core.rtc" --output core.rtc app.rt
refuses 'would overwrite' object -O3 --profile core.rtc --output ./core.rtc app.rt
ln -s core.rtc link.rtc
refuses 'would overwrite' object -O3 --profile core.rtc --output link.rtc app.rt
ln core.rtc hard.rtc
refuses 'would overwrite' object -O3 --profile core.rtc --output hard.rtc app.rt
refuses 'would overwrite' object -O3 --profile ./missing.rtc --output missing.rtc app.rt
refuses 'would overwrite' object -O3 --profile nope/../missing.rtc --output missing.rtc app.rt
cmp core.rtc core.codegen-interface
[[ $(cat link.rtc) == "$(cat core.codegen-interface)" ]]
[[ $(cat hard.rtc) == "$(cat core.codegen-interface)" ]]

# An image and an output with different spellings are one file too.
mkdir -p build
echo kept > build/rattle
if "$rattle" link --unproved --crate-name app --library-crates core --image ./build/rattle --output build/rattle 2> errors; then
    echo 'link should have refused to overwrite its image'
    exit 1
fi
grep -qF 'writing build/rattle would overwrite an input' errors
[[ $(cat build/rattle) == kept ]]

# A verdict's list of axioms is an output, but no other step removes one.
echo kept > foo.axioms
if "$rattle" verdict --crate-name app --library-crates core --output foo --image foo.axioms app.rt 2> errors; then
    echo 'verdict should have refused to overwrite its axiom list'
    exit 1
fi
grep -qF 'writing foo.axioms would overwrite an input' errors
[[ $(cat foo.axioms) == kept ]]
echo kept > app.interface.axioms
step interface app --interface core.interface --codegen-interface core.codegen-interface app.rt
[[ $(cat app.interface.axioms) == kept ]]

# A partial executable has a unique name, so a file at the old fixed name is left alone.
"$rattle" build --unproved --crate-name app --library-crates core --output app "core=$core" app=app.rt,core
echo kept > app.partial
echo reserved > app.0.partial
# Once a build reports success, its scratch name is free for another writer.
coproc worker {
    "$rattle" build --unproved --incremental --crate-name app --library-crates core --output app \
        "core=$core" app=app.rt,core 2> errors
}
pid=$worker_PID
writer=${worker[1]}
read -r reply <&"${worker[0]}"
[[ $reply == ok ]]
echo >&"$writer"
read -r reply <&"${worker[0]}"
[[ $reply == ok ]]
[[ ! -e app.1.partial && ! -e app.2.partial ]]
echo reused > app.1.partial
exec {writer}>&-
wait "$pid"
[[ $(cat app.partial) == kept ]]
[[ $(cat app.0.partial) == reserved ]]
[[ $(cat app.1.partial) == reused ]]
[[ -x app ]]

# Force a whole replacement to fail after it releases the old scratch name.
coproc limited_build {
    trap '' XFSZ
    ulimit -f 1
    "$rattle" build --unproved --incremental --threads 1 --crate-name app --library-crates core \
        --output limited "core=$core" app=app.rt,core 2> limited.errors
}
pid=$limited_build_PID
writer=${limited_build[1]}
read -r reply <&"${limited_build[0]}"
[[ $reply == failed ]]
# Startup removes an existing output. Only a later request sets it aside.
echo old > limited
echo >&"$writer"
read -r reply <&"${limited_build[0]}"
[[ $reply == failed ]]
[[ $(grep -cF "can't write limited:" limited.errors) == 2 ]]
[[ ! -e limited && ! -e limited.0.partial ]]
echo reused > limited.0.partial
exec {writer}>&-
status=0
wait "$pid" || status=$?
[[ $status == 1 ]]
[[ $(cat limited.0.partial) == reused ]]

# Distinct paths still produce the same two artifacts.
step codegen-interface app --interface core.interface --codegen-interface core.codegen-interface app.rt
step interface app --interface core.interface --codegen-interface core.codegen-interface \
    --output new.rti --codegen-output new.rtc app.rt
cmp app.interface new.rti
cmp app.codegen-interface new.rtc

# Keep the input spelling fixed while varying the output. A failed command must leave
# both the directory entries and their contents in place, even for a hard link.
mkdir paths
cd paths
echo original > saved
cp saved source
ln source hard
ln -s source soft
mkdir child
collision() {
    local output status
    for output in source ./source "$PWD/source" child/../source hard soft; do
        status=0
        "$rattle" "$@" --crate-name app --output "$output" 2> errors || status=$?
        [[ $status == 1 ]] || { echo "expected exit 1 for $output with $*, got $status"; exit 1; }
        grep -qF "writing $output would overwrite an input" errors || { cat errors; exit 1; }
        [[ -L soft && source -ef hard && source -ef soft ]]
        cmp saved source
    done
}
collision theorem --spec app=source app.rt
collision theorem --antt app=source app.rt
collision logic --logic-hashes hashes --logic app=source
collision theorem --checked-logic source app.rt
collision verdict --image program --axiom source app.rt
collision build --unproved core=lib.rt app=source,core
collision interface source
collision interface --interface source app.rt
collision interface --codegen-interface source app.rt
collision interface --if-io-tests source app.rt
collision theorem --contracts source app.rt
collision theorem --trial --contracts other --records source app.rt
collision object --bodies source app.rt
collision object -O3 --profile source app.rt
collision logic --logic-hashes source
collision link --unproved --image source

# The first equals sign separates the logical name. Punctuation in a proof path is data.
ln source 'p=q,r'
ln source sibling.axioms
ln source aux.rtc
ln source aux.rtg
echo previous > sibling
echo previous > primary
refuses 'would overwrite' theorem --spec 'app=./p=q,r' --output hard app.rt
refuses 'would overwrite' theorem --antt 'app=./p=q,r' --output hard app.rt
refuses 'would overwrite' logic --logic-hashes hashes --logic 'app=./p=q,r' --output hard
refuses 'would overwrite' verdict --image ./source --output sibling app.rt
refuses 'would overwrite' interface --spec app=source --codegen-output aux.rtc --output primary app.rt
refuses 'would overwrite' bodies --antt app=source --export-output aux.rtg --output primary app.rt
refuses 'both outputs' interface --codegen-output aux.rtc --output hard app.rt
refuses 'both outputs' bodies --export-output ./new.rtg --output new.rtg app.rt
[[ ! -e new.rtg && $(cat primary) == previous && $(cat sibling) == previous ]]
for name in hard 'p=q,r' sibling.axioms aux.rtc aux.rtg; do
    [[ source -ef "$name" ]]
done
cmp saved source

# Two outputs can alias even when the image is unrelated.
echo previous > result
ln result result.axioms
refuses 'both outputs' verdict --image elsewhere --output result app.rt
[[ result -ef result.axioms && $(cat result) == previous ]]
