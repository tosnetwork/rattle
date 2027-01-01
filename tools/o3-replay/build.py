# Copyright 2026 TOS Network
"""Build one baseline and five independent variants from pinned Git trees."""

import argparse
import hashlib
import json
import os
import shutil
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent
BASE = "3237c1496bb7566637d2bacf51c67d8c984d4e56"
CHANGES = {
    "emit": "558b944a8edfd5c5b6cfd7c00878bedd41fdbcbc",
    "layout": "2088dd32b69f3dbd0f6bf1f4e69383349e344f2a",
    "loads": "352ab7bd79f42273266d5bcf760ab930b4e55bb4",
    "expand": "1941830450120854bf1902daea186b95c56af424",
    "spill": "73007efe3f0a873ce856f149e532d78cb52652bb",
}
O3 = "compiler/backend/codegen/optimizing"
TARGETS = {
    "emit": f"{O3}/emit/tests:o3_emit_tests",
    "layout": "compiler/backend/abi/layout/tag_bench:tag_bench",
    "loads": f"{O3}/passes/simplify/tests/word_runs:word_runs",
    "expand": f"{O3}/passes/expand/tests/radial_runs:radial_runs",
    "spill": f"{O3}/passes/alloc/tests/slot_runs:slot_runs",
    "runs": f"{O3}/tests/runs:o3_runs",
    "corpus": f"{O3}/tests/corpus:o3_corpus",
    "cli": "compiler/cli/rattle:diagnostic",
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(*args, **kwargs):
    subprocess.run(args, check=True, **kwargs)


def guard():
    if path := os.getenv("REPLAY_GUARD"):
        run("bash", path, "true")


def prepare(root):
    for name in ("layout", "loads", "expand", "spill"):
        package = root / TARGETS[name].split(":")[0]
        (package / "src").mkdir(parents=True)
        shutil.copyfile(HERE / f"{name}.rt", package / "src/main.rt")
        shutil.copyfile(HERE / f"{name}.bazel", package / "BUILD.bazel")
    lib = root / O3 / "passes/alloc/src/lib.rt"
    text = lib.read_text()
    for module in ("assign", "order", "vregs"):
        text = text.replace(f"\nmod {module};", f"\npub mod {module};")
    lib.write_text(text)
    emit = root / O3 / "emit/tests/src/main.rt"
    original = emit.read_text()
    emit.write_text(
        original[: original.index("fn main() {")] + (HERE / "emit.rt").read_text()
    )
    for name in ("corpus", "emit", "runs"):
        build = root / TARGETS[name].split(":")[0] / "BUILD.bazel"
        build.write_text(
            build.read_text().replace(
                "    const_eval = True,",
                "    const_eval = True,\n    o3 = True,\n    fallback = False,",
            )
        )
    # Keep the CLI's own profile training out of the measurement.
    build = root / "compiler/cli/rattle/BUILD.bazel"
    text = build.read_text()
    block = text[text.index("rattle_binary(") : text.index("verdict_test(")]
    block = (
        block.replace('name = "rattle"', 'name = "diagnostic"')
        .replace("proves_on_build = False", "proved = False")
        .replace('axioms = ["antt"]', "axioms = []")
        .replace("threads = 8", "threads = 4")
    )
    build.write_text(
        text
        + "\n"
        + "\n".join(
            line
            for line in block.splitlines()
            if not line.strip().startswith(("o3 =", "profile =", "whole_program ="))
        )
        + "\n"
    )


def targets(variant):
    if variant == "base":
        return list(TARGETS)
    return [variant, "cli", "corpus"] + (["runs"] if variant == "loads" else [])


def build(out, seed):
    out.mkdir()
    repo = out / "tree"
    guard()
    run("git", "clone", "-q", "--no-checkout", "--no-hardlinks", HERE.parents[1], repo)
    run("git", "checkout", "-q", "--detach", BASE, cwd=repo)
    root = repo / "rattle"
    (root / "build").mkdir(exist_ok=True)
    shutil.copy2(seed, root / "build/rattle")
    prepare(root)
    meta = {"base": BASE, "changes": CHANGES, "seed": digest(seed), "binaries": {}}
    for variant in ("base", *CHANGES):
        names = targets(variant)
        if variant != "base":
            sha = CHANGES[variant]
            patch = subprocess.check_output(["git", "diff", sha + "^1", sha], cwd=repo)
            run("git", "apply", "-", input=patch, cwd=repo)
        print("Building", variant, flush=True)
        guard()
        with (out / f"{variant}.log").open("w") as log:
            run(
                "bazel",
                "--batch",
                f"--output_base={out}/bazel",
                "build",
                "--define",
                "checked=off",
                "--jobs=4",
                *(
                    [f"--disk_cache={cache}"]
                    if (cache := os.getenv("REPLAY_CACHE"))
                    else []
                ),
                *["//" + TARGETS[n] for n in names],
                cwd=root,
                stdout=log,
                stderr=subprocess.STDOUT,
            )
        for name in names:
            path = out / f"{variant}-{name}"
            shutil.copy2(root / "bazel-bin" / TARGETS[name].replace(":", "/"), path)
            meta["binaries"][path.name] = digest(path)
        if variant != "base":
            run("git", "apply", "--reverse", "-", input=patch, cwd=repo)
    (out / "build.json").write_text(json.dumps(meta, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("seed", type=Path)
    args = parser.parse_args()
    build(args.directory.resolve(), args.seed.resolve())
