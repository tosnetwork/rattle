#!/usr/bin/env python3
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Check the single-invocation JSON report against the text invocation."""

import json
import os
import subprocess
import sys
from pathlib import Path


def run():
    work = Path(sys.argv[1])
    work.mkdir(parents=True, exist_ok=True)
    compiler = Path(os.environ["RATTLE"]).absolute()
    common = ["--crate-name", "app", "--output", work / "out"]

    def invoke(step, args, status=1, threads=2, expected=()):
        cmd = [compiler, step, *common, "--threads", str(threads), *args]
        text = subprocess.run(cmd, capture_output=True, check=False)
        report = subprocess.run(
            [*cmd, "--diagnostic-format", "json"], capture_output=True, check=False
        )
        if text.returncode != status or report.returncode != status:
            raise ValueError(
                (text.returncode, report.returncode, text.stderr, report.stderr)
            )
        if text.stdout or report.stderr != text.stderr:
            raise ValueError((text.stdout, text.stderr, report.stderr))
        for part in expected:
            if text.stderr.count(part) != 1:
                raise ValueError((part, text.stderr))
        data = json.loads(report.stdout)
        if data["version"] != 1 or any(
            error["severity"] != "error" or not error["message"]
            for error in data["diagnostics"]
        ):
            raise ValueError(data)
        return data

    def build(name, source, status=1, threads=2):
        path = work / name
        if source is not None:
            path.write_text(source, encoding="utf-8")
        return invoke("build", ["--unproved", f"app={path}"], status, threads)

    def single(data, kind):
        [entry] = data["diagnostics"]
        if data["error_count"] != 1 or entry["kind"] != kind:
            raise ValueError(data)
        return entry

    def at(name, token):
        file = work / name
        content = file.read_bytes()
        start = content.index(token)
        return {"file": str(file), "start_byte": start, "end_byte": start + len(token)}

    ok = build("ok.rt", "fn main() -> u8 { 0 }\n", 0)
    if ok != {"version": 1, "error_count": 0, "diagnostics": []}:
        raise ValueError(ok)

    arms = work / "arms.rt"
    arms.write_text(
        "fn main() -> u8 {\n    match 1u8 {\n        other => 0,\n        1 => 1,\n    }\n}\n",
        encoding="utf-8",
    )
    for level in ([], ["--baseline"]):
        found = invoke(
            "build",
            ["--unproved", *level, f"app={arms}"],
            status=0,
            expected=(
                b"warning: unreachable match arm",
                b"arms.rt:4:9",
                b"note: this binding matches every value",
                b"arms.rt:3:9",
            ),
        )
        if found != ok:
            raise ValueError(found)

    item = work / "item.rs"
    item.write_text(
        "macro_rules! outer { ($($t:tt)*) => { inner! { $($t)* } }; }\n"
        "macro_rules! inner { ($($t:tt)*) => { fn main() -> u8 { match 1u8 { $($t)* } } }; }\n"
        "outer! {\n    value => 0,\n    1 => 1,\n}\n",
        encoding="utf-8",
    )
    found = invoke(
        "build",
        ["--unproved", f"app={item}"],
        status=0,
        expected=(b"warning: unreachable match arm", b"item.rs:5:5", b"item.rs:4:5"),
    )
    if found != ok:
        raise ValueError(found)

    item.write_text(
        "macro_rules! make { () => { fn main() -> u8 { match 1u8 { x => 0, 1 => 1 } } }; }\n"
        "make!();\n",
        encoding="utf-8",
    )
    found = invoke(
        "build",
        ["--unproved", f"app={item}"],
        status=0,
        expected=(
            b"warning: unreachable match arm",
            b"item.rs:2:1",
            b"note: this macro",
        ),
    )
    if found != ok:
        raise ValueError(found)

    for options in (
        ["--incremental"],
        ["--watch"],
        ["--if-io-tests", "unused"],
        ["--diagnostic-format", "unknown"],
    ):
        rejected = subprocess.run(
            [
                compiler,
                "build",
                *common,
                "--unproved",
                f"app={work / 'ok.rt'}",
                "--diagnostic-format",
                "json",
                *options,
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=30,
            check=False,
        )
        if (
            rejected.returncode != 1
            or rejected.stdout
            or b"diagnostic" not in rejected.stderr
        ):
            raise ValueError(rejected)

    syntax = 'quote"雪.rt'
    error = single(build(syntax, "// 雪\nfn main( { }\n", threads=1), "syntax")
    if error["location"] != at(syntax, b"{") or error["macro_expansion"]:
        raise ValueError(error)

    nested = """// 雪
macro_rules! inner { () => { missing() }; }
macro_rules! outer { () => { inner!() }; }
fn main() { outer!(); }
"""
    error = single(build("nested.rs", nested), "resolve")
    if error["location"] != at("nested.rs", b"outer!()") or error[
        "macro_expansion"
    ] != [at("nested.rs", b"missing"), at("nested.rs", b"inner!()")]:
        raise ValueError(error)

    error = single(build('missing"file.rt', None), "build")
    if error["location"] is not None or error["macro_expansion"]:
        raise ValueError(error)

    many = "".join(f"fn f{i}(x: Missing{i}) {{}}\n" for i in range(105))
    data = build("many.rt", many + "fn main() {}\n")
    if data["error_count"] != 105 or len(data["diagnostics"]) != 100:
        raise ValueError(data)

    for file, prefix in (("two.rt", ""), ("kept.rt", "#[cfg(test)]\n")):
        two = work / file
        two.write_text(
            f"{prefix}fn a(x: MissingA) {{}}\n{prefix}fn b(x: MissingB) {{}}\n",
            encoding="utf-8",
        )
        data = invoke("theorem", ["--tests", "--untracked", two])
        if data["error_count"] != 2 or [
            (entry["kind"], entry["location"]) for entry in data["diagnostics"]
        ] != [("resolve", at(file, name)) for name in (b"MissingA", b"MissingB")]:
            raise ValueError(data)

    logic = ["--logic-hashes", os.environ["LOGIC_HASHES"]]
    for name, root in zip(sys.argv[2::2], sys.argv[3::2]):
        logic.extend(["--logic", f"{name}={root}"])
    wrong = work / "wrong.rt"
    wrong.write_text(
        "// 雪\npub fn answer() -> u8 ensures { result ≡ 1 } { 0 }\n", encoding="utf-8"
    )
    error = single(invoke("theorem", [*logic, "--untracked", wrong]), "proof")
    point = at("wrong.rt", b"pub")
    point["end_byte"] = point["start_byte"]
    if (
        error["location"] != point
        or error["macro_expansion"]
        or "answer" not in error["message"]
    ):
        raise ValueError(error)

    # A rejected whole-function answer keeps both source locations in one report.
    hand = work / "Lib.antt"
    hand.write_text(
        "from RattleGenerated.Prelude use ThisTarget\n"
        "mod proofs ⦃this_target : ThisTarget⦄ where\n"
        "use Rattle.app.crate.needs as needs\n"
        "pub answer {𝓁} : needs.answer-needs {𝓁}\n"
        "answer = record {}\n",
        encoding="utf-8",
    )
    data = invoke(
        "theorem", [*logic, "--untracked", "--antt", f"Lib.antt={hand}", wrong]
    )
    rejected, context = data["diagnostics"]
    if (
        data["error_count"] != 2
        or rejected["kind"] != "proof"
        or rejected["location"]["file"] != str(hand)
        or context["kind"] != "proof"
        or context["location"] != point
        or "answers in proofs/ failed to check" not in context["message"]
        or "goal " not in context["message"]
    ):
        raise ValueError(data)


if __name__ == "__main__":
    run()
