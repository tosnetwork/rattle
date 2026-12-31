# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Compare the two checked-in Rattle fixtures and their C peers against common types."""

import subprocess
from pathlib import Path

FFI = Path(__file__).resolve().parent.parent
SIZES = (17, 21, 24, 33, 40, 49, 56, 57)


def require(source, declaration):
    if " ".join(source.split()).count(declaration) != 1:
        raise SystemExit(f"expected exactly one Rattle declaration: {declaration}")


def compile_only(source):
    return subprocess.run(
        ["cc", "-std=c11", "-fsyntax-only", "-x", "c", "-"],
        input="#include <stddef.h>\n" + source,
        capture_output=True,
        check=False,
        text=True,
    )


def compare(source, checks, original, mutant, diagnostic):
    if source.count(original) != 1:
        raise SystemExit(f"cannot isolate {original}")
    bad = compile_only(source.replace(original, mutant) + checks)
    if bad.returncode != 1 or diagnostic not in bad.stderr:
        raise SystemExit(f"expected rejection for {diagnostic}\n{bad.stderr}")
    good = compile_only(source + checks)
    if good.returncode:
        raise SystemExit(good.stderr)
    print(f"{diagnostic}: mismatch rejected, original accepted")


def two_words():
    folder = FFI / "two_words"
    rt = (folder / "src/main.rt").read_text()
    require(
        rt, "#[repr(C)] #[derive(Clone, Copy)] struct Pair { first: u64, second: u64, }"
    )
    require(rt, 'type Callback = extern "C" fn(u64) -> Pair;')
    require(
        rt,
        'unsafe extern "C" { safe fn call_on_two_coroutines(callback: Callback) -> u64;',
    )
    checks = """
_Static_assert(_Generic((Callback)0, Pair (*)(uint64_t): 1, default: 0), "Callback");
_Static_assert(_Generic(&call_on_two_coroutines, uint64_t (*)(Callback): 1, default: 0), "call");
_Static_assert(sizeof(Pair) == 16 && _Alignof(Pair) == 8 &&
               offsetof(Pair, first) == 0 && offsetof(Pair, second) == 8 &&
               _Generic(((Pair*)0)->first, uint64_t: 1, default: 0) &&
               _Generic(((Pair*)0)->second, uint64_t: 1, default: 0), "Pair layout");
"""
    compare(
        (folder / "turns.c").read_text(),
        checks,
        "first, second;",
        "second, first;",
        "Pair layout",
    )


def wide_results():
    folder = FFI / "wide_results"
    rt = (folder / "src/main.rt").read_text()
    require(
        rt,
        "#[repr(C)] #[derive(Clone, Copy)] struct Bytes<const SIZE: usize>([u8; SIZE]);",
    )
    require(
        rt,
        'type Make<const SIZE: usize> = extern "C" fn(u8, i32, i32, i32, i32, i32, u64) -> Bytes<SIZE>;',
    )
    imports = rt.split('unsafe extern "C" {', 1)
    if len(imports) != 2:
        raise SystemExit("missing extern C block")
    rt = imports[1].split("}", 1)[0]
    checks = ""
    for n in SIZES:
        require(
            rt,
            f"safe fn make_{n}(first: u8, _: i32, _: i32, _: i32, _: i32, e: i32, step: u64) -> Bytes<{n}>;",
        )
        checks += f"""
typedef Bytes{n} Expected{n}(uint8_t, int32_t, int32_t, int32_t, int32_t, int32_t, uint64_t);
_Static_assert(_Generic((Make{n}*)0, Expected{n}*: 1, default: 0), "Make{n} parameters");
_Static_assert(_Generic(&make_{n}, Expected{n}*: 1, default: 0), "make_{n}");
_Static_assert(sizeof(Bytes{n}) == {n} && _Alignof(Bytes{n}) == 1 &&
               offsetof(Bytes{n}, bytes) == 0 &&
               _Generic(&((Bytes{n}*)0)->bytes, uint8_t (*)[{n}]: 1, default: 0), "Bytes{n}");
"""
    compare(
        (folder / "wide.c").read_text(),
        checks,
        "int, uint64_t);",
        "int, uint32_t);",
        "Make17 parameters",
    )


if __name__ == "__main__":
    two_words()
    wide_results()
