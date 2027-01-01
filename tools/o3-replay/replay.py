# Copyright 2026 TOS Network
"""Check pinned outputs, then measure matched stock and single-change pairs."""

import argparse
import ast
import json
import re
import subprocess
import tempfile
from pathlib import Path
from statistics import median

from build import BASE, CHANGES, HERE, O3, digest, guard, targets

EXPECTED = json.loads((HERE / "expected.json").read_text())
TAGS = {
    key: ast.literal_eval(values)
    for key, values in re.findall(
        r'"(\w+)" => vec!(\[.*?\]),', (HERE / "layout.rt").read_text()
    )
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def shape(tags):
    require(tags == sorted(set(tags)), "expected increasing, unique tags")
    # The wrapping interval wins a tie, then the earliest interior gap.
    length, _, neg = max(
        ((b - a - 1) % 65536, a == tags[-1], -a)
        for a, b in zip(tags, tags[1:] + tags[:1])
    )
    return f"{len(tags)} {[2, 2, 0, 2, (1 - neg) % 65536, length]}"


def cases(change):
    if change == "layout":
        for key, count in zip(
            ("small", "protocol", "keys", "errno", "ether"),
            (25000, 32, 400, 3000, 4000),
        ):
            yield key, [key, count]
    if change == "spill":
        for size, repeats in [
            (96, 3000),
            (2047, 30),
            (2048, 30),
            (8192, 6),
            (65536, 1),
        ]:
            yield str(size), [size, 1, 1, repeats]
        yield "two-files", [2048, 2, 3, 20]
    if change == "loads":
        for key in EXPECTED["loads"]:
            n, offset, change_id = key.split("-")
            yield key, [n, offset, change_id, 4000 if int(n) <= 8 else 100]
    if change == "expand":
        for key in EXPECTED["expand"]["base"]:
            dim, default = key.split("-")
            yield (
                key,
                [dim, default, {"3": 1000, "8": 100, "9": 100, "11": 25, "17": 1}[dim]],
            )
    if change == "emit":
        for key in EXPECTED["emit"]:
            yield key, [key]


def bank(root):
    libs = ["core", "os", "access", "heap", "global", "alloc", "std"]
    deps = [
        "",
        ",core",
        ",core,os",
        ",core,access,os",
        ",core",
        ",core,global",
        ",core,access,alloc,global,heap,os",
    ]
    return [
        "build",
        "-O3",
        "--no-fallback",
        "--threads",
        "1",
        "--unproved",
        "--crate-name",
        "bank",
        "--output",
        "bank",
        "--library-crates",
        ",".join(libs),
        *[
            f"{name}={root}/library/{name}/src/lib.rt{edges}"
            for name, edges in zip(libs, deps)
        ],
        f"bank={root}/tests/first_programs/bank/src/main.rt,core,std",
    ]


def sample(folder, box, command, phase):
    guard()
    result = subprocess.check_output(
        [
            folder / "bazel/install/linux-sandbox",
            "-W",
            box,
            "-N",
            "-T",
            "180",
            "--",
            "/usr/bin/python3",
            "-I",
            HERE / "sample.py",
            phase,
            *map(str, command),
        ]
    )
    return json.loads(result)


def one(folder, variant, kind, key, args, phase):
    root = folder / "tree/rattle"
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        box = Path(tmp)
        exe = folder / f"{variant}-{kind}"
        if kind == "cli":
            # File names are embedded in the output. Pin a relative source path.
            (box / "tree").symlink_to(root)
            args = bank(Path("tree"))
        data = sample(folder, box, [exe, *args], phase)
        out = box / "out"
        data["output"] = digest(out)
        if kind == "cli":
            binary = box / "bank"
            data["output"] = digest(binary)
            require(data["output"] == EXPECTED["bank"], "bank image mismatch")
            sample(folder, box, [binary], "execute")
            want = root / "tests/first_programs/bank/expected.txt"
            require(out.read_bytes() == want.read_bytes(), "wrong bank behavior")
        elif kind == "corpus":
            require(
                digest(box / "err") == EXPECTED[kind],
                "O3 corpus counters or refusals changed",
            )
            require(
                out.read_bytes() == (root / O3 / "tests/corpus/stdout").read_bytes(),
                "wrong corpus output",
            )
        elif kind == "layout":
            require(out.read_text().strip() == shape(TAGS[key]), key)
        elif kind == "spill":
            # The fixture asserts every slot and both high-water marks.
            require(int(out.read_text()) > 0, key)
        elif kind == "expand":
            require(
                int(out.read_text()) == args[2] * EXPECTED["sizes"][variant][key], key
            )
        elif kind == "emit":
            require(out.read_text().strip() == EXPECTED["summaries"][key], key)
        else:
            require(data["output"] == EXPECTED[kind][key], f"{variant} {kind} {key}")
        return data


def check_images(folder, change):
    if change not in ("expand", "emit"):
        return
    for key, args in cases(change):
        for variant in ("base", change):
            with tempfile.TemporaryDirectory(dir=folder) as tmp:
                box = Path(tmp)
                exe = folder / f"{variant}-{change}"
                params = [*args[:2], 1] if change == "expand" else args
                sample(folder, box, [exe, *params, "dump"], "check")
                expected = (
                    EXPECTED[change][variant]
                    if change == "expand"
                    else EXPECTED[change]
                )
                require(
                    digest(box / "out") == expected[key],
                    f"{variant} {change} image {key}",
                )
                if change == "expand":
                    (box / "out").rename(box / "body.bin")
                    sample(
                        folder,
                        box,
                        [
                            "gcc",
                            "-O2",
                            "-Wall",
                            "-Wextra",
                            "-Werror",
                            HERE / "oracle.c",
                            HERE / "entry.S",
                            "-o",
                            "oracle",
                        ],
                        "check",
                    )
                    sample(folder, box, [box / "oracle", *args[:2]], "check")
                    total, seven, eleven, other = map(
                        int, (box / "out").read_text().split()
                    )
                    require(
                        total == seven + eleven == 1 << int(args[0])
                        and other == (0 if int(args[1]) else 4 * total),
                        "switch coverage",
                    )


def verify_build(folder):
    info = json.loads((folder / "build.json").read_text())
    require(info["base"] == BASE and info["changes"] == CHANGES, "revision mismatch")
    for variant in ["base", *CHANGES]:
        for name in targets(variant):
            filename = f"{variant}-{name}"
            require(digest(folder / filename) == info["binaries"][filename], filename)


def replay(folder, output, rounds):
    verify_build(folder)
    require(rounds >= 2 and rounds % 2 == 0, "use an even number of pairs")
    with output.open("x") as stream:
        for change in CHANGES:
            check_images(folder, change)
            suite = [(change, k, a) for k, a in cases(change)]
            suite.extend([("corpus", "24", []), ("cli", "bank", [])])
            for kind, key, args in suite:
                ratios = []
                for phase, count in [("time", rounds), ("rss", 4)]:
                    for index in range(count):
                        order = ["base", change]
                        if index % 2:
                            order.reverse()
                        pair = {
                            v: one(folder, v, kind, key, args, phase) for v in order
                        }
                        if kind != "expand":
                            require(
                                pair["base"]["output"] == pair[change]["output"], key
                            )
                        if phase == "time":
                            ratios.append(pair["base"]["ns"] / pair[change]["ns"])
                        print(
                            json.dumps(
                                {
                                    "change": change,
                                    "kind": kind,
                                    "key": key,
                                    "phase": phase,
                                    "index": index,
                                    "pair": pair,
                                }
                            ),
                            file=stream,
                            flush=True,
                        )
                print(change, kind, key, round(median(ratios), 3), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rounds", type=int, default=8)
    options = parser.parse_args()
    replay(options.directory.resolve(), options.output, options.rounds)
