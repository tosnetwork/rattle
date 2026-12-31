# Method lookup through a boxed string

Copyright 2026 TOS Network

This example tracks [the dispatch difference reported by @alexy](https://github.com/anthropics/rattle/issues/1743).
Each implementation returns a unique marker. The string slice returns
11, the byte returns 22 and the generic box implementation returns 33.
Both ordinary calls have the same spelling apart from the receiver.

| Receiver and call | Rattle MIR interpreter | rustc 1.94.1 |
|---|---:|---:|
| `text.which()` on Box of str | 11 | 33 |
| `(*text).which()` | 11 | 11 |
| `<str as Which>::which(&*text)` | 11 | 11 |
| `<Box<str> as Which>::which(&text)` in qualified.rs | rejected | 33 |
| `number.which()` on Box of u8 | 33 | 33 |
| `(*number).which()` | 22 | 22 |
| `<u8 as Which>::which(&*number)` | 22 | 22 |
| `<Box<u8> as Which>::which(&number)` | 33 | 33 |

## Reproduce

From the inner `rattle/` directory on Linux with a built compiler, run

```sh
set -e
bazel test --define checked=off //examples/boxed_method:all
out=$(mktemp -d)
rustc --version
for file in src/main.rs qualified.rs; do
    name=${file##*/}
    rustc --edition=2021 --emit=mir="$out/$name.mir",link="$out/$name.bin" "examples/boxed_method/$file"
    "$out/$name.bin"
    grep 'as Which>::which' "$out/$name.mir"
done
```

The interpreter test runs the generated .rtm files and checks each
position against expected.txt. Changing only the str marker from 11 to
57 changes all three text results to 57 and leaves the byte row unchanged.
The unoptimized rustc MIR instead calls the box implementation at the
first text site. The other four executable tests compare Rattle's native
output with the same file.

The sixth test checks the diagnostic for qualified.rs, which adds the
explicit outer call. Rattle rejects str as a type argument here even with
`?Sized`. See `compiler/typeck/src/message.rt:101` and the separate
`BoxStr` form in `library/third_party/allocator-api2/alloc/src/boxed.rt:21`.
There is no executable result for the rejected call.

If the intended policy belongs to str, name it explicitly. When the
outer implementation matters, avoid relying on dot syntax across these
toolchains. These tests record current behavior. Revisit both expected
files if support for unsized type arguments changes.
