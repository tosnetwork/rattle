# Copyright 2026 TOS Network
"""Bootstrap the experimental x64 compiler with native tools, without a shell."""

import argparse
import hashlib
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

from acceptance import (
    BANK,
    bank_source,
    check_failures,
    check_linked_runtime,
    check_mutations,
    reject,
)
from build_runtime import read_routines
from pe import check_image

ROOT = Path(__file__).resolve().parents[2] / "rattle"
CLI = "compiler/cli/rattle"
LIBRARIES = "core,os,access,global,alloc,heap,std"
TARGET = "x86_64-windows"


def dependencies(label, *, proofs=False):
    if label != "library/core":
        yield "library/core"
    path = Path(label.split(":")[0]) / "BUILD.bazel"
    for line in path.read_text(encoding="utf-8").splitlines():
        dep = re.match(r'^ *(?:deps = \[)?"//([^"]+)"', line)
        if dep and (
            proofs or not dep[1].startswith(("compiler/antt", "compiler/proving/"))
        ):
            yield dep[1]


def name(label):
    return re.split("[/:]", label)[-1]


def graph(work, *, root=CLI, proofs=False):
    # Mirror bootstrap/steps.sh in dependency order. Only the experimental
    # command omits the proof crates, as in Qubitpage's cli/windows/make.sh.
    visiting = set()
    built = {}
    inputs = []
    roots = {
        CLI: work / "src/main.rt",
        "compiler_source": work / "source-hash/lib.rt",
        "table_listings": work / "listings/lib.rt",
        "logic_hashes": work / "logic-hashes/src/lib.rt",
    }

    def visit(label):
        key = name(label)
        if label in visiting:
            raise ValueError(f"dependency cycle at {label}")
        if key in built:
            if built[key] != label:
                raise ValueError(f"duplicate crate name {key}")
            return
        visiting.add(label)
        deps = list(dependencies(label, proofs=proofs))
        for dep in deps:
            visit(dep)
        visiting.remove(label)
        path = roots.get(label, roots.get(key))
        if path is None:
            path = Path(label.split(":")[0]) / "src/lib.rt"
        if not path.is_file() and key != "compiler_source":
            raise FileNotFoundError(path)
        inputs.append((key, path, list(map(name, deps))))
        built[key] = label

    visit(root)
    return inputs


def prepare(work, antt):
    work.mkdir(parents=True)
    src = work / "src"
    shutil.copytree("compiler/cli/windows/src", src)
    (src / "build").mkdir()
    common = Path(CLI) / "src"
    for module in [
        "bodies",
        "build",
        "config",
        "expand",
        "foreign",
        "interpret",
        "notes",
        "testing",
        "verified",
    ]:
        shutil.copyfile(common / f"{module}.rt", src / f"{module}.rt")
    for module in [
        "crates",
        "executable",
        "failure",
        "fresh",
        "incremental",
        "jobs",
        "kept",
        "round",
        "schedule",
        "sources",
        "specialized",
        "stamp",
    ]:
        file = Path("build") / f"{module}.rt"
        shutil.copyfile(common / file, src / file)
    build = src / "build.rt"
    text = build.read_text(encoding="utf-8")
    for pattern, replacement in [
        (r"^mod whole;\n", ""),
        (r"^        Generator::Optimizing => \{\n(?s:.*?)^        \}\n", ""),
        (
            r"Generator::Optimizing if is_unproved_only\(arguments\) =>",
            "Generator::Optimizing =>",
        ),
    ]:
        text, count = re.subn(pattern, replacement, text, flags=re.MULTILINE)
        if count != 1:
            raise ValueError(f"unexpected build module for {pattern}")
    build.write_text(text, encoding="utf-8", newline="\n")
    tables = Path("compiler/backend/abi/tables")
    listing = work / "listings/lib.rt"
    listing.parent.mkdir()
    output = subprocess.check_output(
        [
            antt,
            "nf",
            "--whole",
            "--no-cache",
            tables / "assembly/src/Print.antt",
            "text",
        ]
    )
    listing.write_bytes(
        (tables / "listings/line.rt").read_bytes()
        + output.replace(b'"', b"").replace(b"\r\n", b"\n")
    )
    inputs = graph(work)
    return source_inputs(work, inputs)


def source_inputs(work, inputs):
    # Include the actual Windows command and generated ABI tables in this
    # compiler's identity. Keep the output folder out of the identity.
    records = []
    for key, path, deps in inputs:
        records.append(f"{key}={','.join(deps)}\n")
        if key == "compiler_source":
            continue
        for file in path.parent.rglob("*.rt"):
            digest = hashlib.sha256(file.read_bytes()).hexdigest()
            records.append(
                f"{digest}  {key}/{file.relative_to(path.parent).as_posix()}\n"
            )
    identity = hashlib.sha256("".join(sorted(records)).encode()).hexdigest()[:16]
    source = work / "source-hash/lib.rt"
    source.parent.mkdir()
    source.write_bytes(
        f'#![dialect(Rust)]\npub const HASH: &[u8] = b"{identity}";\n'.encode()
    )
    return [f"{key}={','.join([path.as_posix(), *deps])}" for key, path, deps in inputs]


LEVELS = {"dev": [], "baseline": ["--baseline"], "O3": ["-O3"]}


def compile_program(
    compiler, output, inputs, crate, level, jobs, *, dll=None, no_fallback=False
):
    args = [
        "build",
        "--unproved",
        *(["--no-fallback"] if no_fallback else []),
        "--threads",
        str(jobs),
        *(["--unchecked-targets"] if crate == "rattle" else []),
        "--target",
        TARGET,
        "--crate-name",
        crate,
        "--output",
        output.as_posix(),
        "--library-crates",
        LIBRARIES,
        *(["--dll", dll.as_posix()] if dll is not None else []),
        *inputs,
    ]
    args[2:2] = LEVELS[level]
    response = output.with_suffix(".args")
    response.write_bytes(("\n".join(args) + "\n").encode())
    subprocess.run([compiler, "@" + response.as_posix()], check=True)
    data = output.read_bytes()
    check_image(data)
    print(hashlib.sha256(data).hexdigest(), output, flush=True)


def strict_release_images(compiler, work, libs, jobs, routines):
    # Adapt the single-crate and nested cross-crate cases from
    # olekspa/rattle-windows-compiler@86829d4c5e port/bootstrap/check_release.py.
    root = work / "strict-release"
    root.mkdir()
    for name, text in {
        "calls": """fn choose(x: u8, flag: bool) -> u8 {
    if flag { x } else { 17 }
}
fn main() -> u8 { choose(42, true) }
""",
        "helper": "pub mod nested;\n",
        "nested": """pub fn choose(flag: bool, first: u8, other: u8) -> u8 {
    if flag { first } else { other }
}
""",
        "app": "fn main() -> u8 { helper::nested::choose(false, 9, 73) }\n",
    }.items():
        header = "" if name == "nested" else f'#![targets("{TARGET}")]\n'
        (root / f"{name}.rt").write_text(header + text, encoding="utf-8", newline="\n")
    helper = f"helper={root.as_posix()}/helper.rt,core"
    for name, expected, deps in (("calls", 42, []), ("app", 73, [helper])):
        entry = f"{name}={root.as_posix()}/{name}.rt,core,std"
        inputs = [*libs, *deps, entry + (",helper" if deps else "")]
        image = root / f"{name}.exe"
        compile_program(compiler, image, inputs, name, "O3", jobs, no_fallback=True)
        check_linked_runtime(image.read_bytes(), routines)
        # Derive the negative case from the exact successful invocation.
        # A dropped --no-fallback would turn this into a valid Baseline build.
        options = image.with_suffix(".args").read_text(encoding="utf-8").splitlines()
        options[options.index("-O3")] = "--baseline"
        refused = root / f"{name}-refused.exe"
        options[options.index(image.as_posix())] = refused.as_posix()
        response = refused.with_suffix(".args")
        response.write_bytes(("\n".join(options) + "\n").encode())
        reject(
            compiler,
            ["@" + response.as_posix()],
            "`--no-fallback` needs `-O3`",
            refused,
            preserve=True,
        )
        yield image, expected


def check_strict_release(compiler, work, libs, jobs, routines):
    for image, expected in strict_release_images(compiler, work, libs, jobs, routines):
        result = subprocess.run(
            [image.resolve()], check=False, capture_output=True, timeout=30
        )
        if result.returncode != expected or result.stdout or result.stderr:
            raise ValueError(f"unexpected strict release result: {result!r}")
        print("O3 --no-fallback", image.name, "returned", expected, flush=True)


def bootstrap(args):
    if sys.platform != "win32" or platform.machine().lower() not in {"amd64", "x86_64"}:
        raise SystemExit("native x64 Windows required")
    os.chdir(ROOT)
    work = Path("build/windows-native")
    routines = read_routines(Path("compiler/backend/runtime_windows/src/blobs.rt"))
    inputs = prepare(work, args.antt)
    libs = [row for row in inputs if row.partition("=")[0] in LIBRARIES.split(",")]
    if [row.partition("=")[0] for row in libs] != LIBRARIES.split(","):
        raise ValueError("unexpected library graph")
    bank = [*libs, f"bank={bank_source(work).as_posix()},core,std"]
    compiler = args.seed
    for stage in range(1, 4):
        dest = work / f"stage{stage}.exe"
        compile_program(
            compiler, dest, inputs, "rattle", "O3" if stage > 1 else "dev", args.jobs
        )
        # The external seed links stage 1. Our backend links later stages.
        if stage > 1:
            check_image(dest.read_bytes(), require_unwind=True)
            check_linked_runtime(dest.read_bytes(), routines)
        compiler = dest.resolve()
        for level in LEVELS:
            example = work / f"bank-{stage}-{level}.exe"
            compile_program(compiler, example, bank, "bank", level, args.jobs)
            check_image(example.read_bytes(), require_unwind=True)
            check_linked_runtime(example.read_bytes(), routines)
            result = subprocess.check_output([example.resolve()], timeout=60)
            if result != (BANK / "expected.txt").read_bytes():
                raise ValueError(f"unexpected bank output {result!r}")
    check_strict_release(compiler, work, libs, args.jobs, routines)
    check_failures(compiler, work, libs, args.jobs)
    check_mutations(work / "bank-3-O3.exe", routines)
    if (work / "stage2.exe").read_bytes() != (work / "stage3.exe").read_bytes():
        raise ValueError("optimized compiler stages differ")
    print("Native x64 experimental bootstrap reproduced. No executable theorem.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--antt", required=True, type=Path)
    parser.add_argument("--seed", required=True, type=Path)
    parser.add_argument("--jobs", type=int, choices=range(1, 9), default=4)
    args = parser.parse_args()
    args.antt = args.antt.resolve(strict=True)
    args.seed = args.seed.resolve(strict=True)
    bootstrap(args)
