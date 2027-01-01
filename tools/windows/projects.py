# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Replay projects with declared dependencies and directory arguments."""

import argparse
import ast
import hashlib
import os
import platform
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from corpus import LEVELS, LIBRARIES, NAMES, copy_case, observe, prepare

# The library linked/mains/tool is exercised through its caller.
PROGRAMS = (
    "library/threads/dialect/ending.rt",
    "language/constants/across_crates/src/main.rt",
    "language/constants/apart/src/main.rt",
    "language/constants/borrowed_values/src/main.rt",
    "language/constants/closures/src/main.rt",
    "language/families/app/src/main.rt",
    "language/futures/app/src/main.rt",
    "language/futures/returned/src/main.rt",
    "language/futures/sent/src/main.rt",
    "language/futures/sizes/src/main.rt",
    "language/hidden/app/src/main.rt",
    "language/linked/app/src/main.rt",
    "language/linked/mains/src/main.rt",
    "language/linked/unused/src/main.rt",
    "language/long_tuples/src/main.rt",
    "language/macros/c/src/main.rt",
    "language/macros/helpers/src/main.rt",
    "language/macros/variables/src/main.rt",
    "language/padded/app/src/main.rt",
    "language/returned/app/src/main.rt",
    "language/ring/b/src/main.rt",
    "language/rival_impls/app/src/main.rt",
    "language/type_ids/src/main.rt",
    "dialect/field_order/src/main.rt",
    "dialect/macros/src/main.rt",
    "dialect/real_types/users/src/main.rt",
)
DIRECTORY_CASES = (
    "library/io/extensions.rt",
    "library/io/threads.rt",
    "library/paths/attributes.rt",
    "library/paths/copies.rt",
    "library/paths/empty.rt",
    "library/paths/flags.rt",
    "library/paths/listing.rt",
    "library/paths/long.rt",
    "library/paths/to_end.rt",
    "library/paths/tree.rt",
)

DIAGNOSTICS = (
    "language/errors/macro_contracts.rt",
    "language/errors/macro_contracts_derive.rt",
    "language/errors/macro_contracts_later.rt",
    "language/errors/target.rt",
    "language/futures/borrowed/twice.rt",
    "language/rival_impls/errors/boxes.rt",
    "language/rival_impls/errors/dyn_form.rt",
    "language/rival_impls/errors/overlap.rt",
    "language/rival_impls/errors/own_rules.rt",
    "language/rival_impls/errors/unsupported.rt",
    "language/rival_impls/lasting/repeated.rt",
    "language/rival_impls/unseen/errors/inferred.rt",
    "language/rival_impls/unseen/errors/mixed.rt",
    "language/rival_impls/unseen/errors/named.rt",
    "language/rival_impls/unseen/errors/private.rt",
)


def rule(folder, kind, src):
    """Read just the literal fields of the selected fixtures. Never run Starlark."""
    tree = ast.parse((folder / "BUILD.bazel").read_text(encoding="utf-8"))
    lists = {
        n.targets[0].id: ast.literal_eval(n.value)
        for n in tree.body
        if isinstance(n, ast.Assign)
        and isinstance(n.targets[0], ast.Name)
        and isinstance(n.value, ast.List)
    }
    matches = []
    for node in ast.walk(tree):
        if not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == kind
        ):
            continue
        fields = {kw.arg: kw.value for kw in node.keywords}
        if kind == "errors_test":
            source = fields["src"]
            if isinstance(source, ast.Name) and source.id == "src":
                # These error groups use a glob with common dependencies.
                pass
            elif ast.literal_eval(source) != src.name:
                continue
        elif kind == "program_test":
            # The neighboring Rust programs compute their .rs roots in a loop.
            if "root" in fields and not isinstance(fields["root"], ast.Constant):
                continue
            root = (
                ast.literal_eval(fields["root"]) if "root" in fields else "src/main.rt"
            )
            if folder / root != src:
                continue
        matches.append(
            {
                key: lists[value.id]
                if isinstance(value, ast.Name)
                else ast.literal_eval(value)
                for key, value in fields.items()
                if key in ("deps", "status", "output", "crate_env")
            }
        )
    if len(matches) != 1:
        raise ValueError(f"expected one {kind} for {src}")
    return matches[0]


def inputs(src, negative, directory):
    folder = src.parent.parent if src.name == "main.rt" else src.parent
    metadata = rule(folder, "errors_test" if negative else "program_test", src)
    name = "app" if negative else folder.name if src.name == "main.rt" else src.stem
    crates = {}
    visited = {}

    def add(key, path, info):
        if key in visited:
            if visited[key] != path or key not in crates:
                raise ValueError(f"conflict or cycle at {key}")
            return
        visited[key] = path
        deps = ["core"]
        for label in info.get("deps", []):
            dep = Path(label[2:])
            if label.startswith("//tests/") and ".." not in dep.parts:
                lib = dep / "src/lib.rt"
                if not lib.exists():
                    lib = lib.with_suffix(".rs")
                add(dep.name, lib, rule(dep, "rattle_library", lib))
            elif label != "//library/" + dep.name or dep.name not in LIBRARIES:
                raise ValueError(label)
            if dep.name not in deps:
                deps.append(dep.name)
        copied = copy_case(path, directory / key)
        crates[key] = f"{key}={copied.as_posix()},{','.join(deps)}"

    add(name, src, metadata)
    args = ["--crate-name", name]
    for key, value in metadata.get("crate_env", {}).items():
        args.extend(["--env", f"{name}/{key}={value}"])
    return [*args, *crates.values()], metadata, folder


def errors(data):
    return [line for line in data.splitlines() if line.startswith(b"error:")]


def verify(compiler, target, libs, src, negative, directory, *, directory_arg=False):
    args, metadata, folder = inputs(src, negative, directory)
    mismatches = []
    for level, flag in LEVELS.items():
        exe = directory / f"{level}.exe"
        result = subprocess.run(
            [
                compiler,
                "build",
                "--unproved",
                flag,
                "--threads",
                "4",
                "--target",
                target,
                "--output",
                exe,
                "--library-crates",
                NAMES,
                *libs,
                *args,
            ],
            capture_output=True,
            timeout=180,
            check=False,
        )
        if negative:
            expected = errors(
                src.with_suffix(".stderr")
                .read_bytes()
                .replace(b"x86_64-linux", target.encode())
            )
            if (
                not expected
                or result.returncode != 1
                or exe.exists()
                or errors(result.stderr) != expected
            ):
                raise ValueError(
                    (src, level, result.returncode, errors(result.stderr), expected)
                )
            print(level, src, len(expected), "diagnostics matched", flush=True)
        else:
            if result.returncode:
                raise ValueError((src, level, result.stderr[:500]))
            row = observe(
                exe, directory / level, os.name == "nt", directory_arg=directory_arg
            )
            expected = (
                (folder / metadata["output"]).read_bytes()
                if "output" in metadata
                else b""
            )
            if (
                row.get("exit") != metadata.get("status", 0)
                or row.get("stdout") != hashlib.sha256(expected).hexdigest()
            ):
                mismatches.append((src, level, row))
            print(level, src, row, flush=True)
    if mismatches:
        raise OutputMismatch(mismatches)


class OutputMismatch(ValueError):
    """The compiler succeeded but the program failed an output or exit check."""


def run(compiler):
    if platform.machine().lower() not in (
        "amd64",
        "x86_64",
    ) or platform.system() not in ("Windows", "Linux"):
        raise SystemExit("requires native x64 Windows or Linux")
    target = "x86_64-windows" if os.name == "nt" else "x86_64-linux"
    with TemporaryDirectory(dir="build") as td:
        root = Path(td)
        libs = prepare(compiler, root, target)
        failures = []
        for negative, names in [
            (False, PROGRAMS + DIRECTORY_CASES),
            (True, DIAGNOSTICS),
        ]:
            for name in names:
                with TemporaryDirectory(dir=root) as folder:
                    try:
                        verify(
                            compiler,
                            target,
                            libs,
                            Path("tests") / name,
                            negative,
                            Path(folder),
                            directory_arg=name in DIRECTORY_CASES,
                        )
                    except OutputMismatch as exc:
                        failures.extend(exc.args[0])
        if failures:
            raise OutputMismatch(failures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    run(parser.parse_args().compiler.resolve(strict=True))
