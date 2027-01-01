# Copyright 2026 TOS Network
"""Build a Windows ARM64 host for x86-64 Linux contracts in a disposable export."""

import argparse
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path

from acceptance import reject
from bootstrap import LIBRARIES
from logic import logic
from prover import host_project, proof_facade, test_contracts

HERE = Path(__file__).resolve().parent
WIN = Path("windows-arm64")
WORK = WIN / "build/proof-host"
COMMAND = WIN / "build/command-probe"
TARGET = '#![targets("aarch64-windows")]'


def replace_once(path, old, new):
    text = path.read_text(encoding="utf-8")
    if text.count(old) != 1:
        raise ValueError(f"unexpected input: {path}")
    path.write_text(text.replace(old, new), encoding="utf-8", newline="\n")


def project(checker):
    WORK.mkdir()
    # The usage and main fingerprints changed with TOS diagnostics.
    # Retain the independent hosted.rt check from the pinned proposal.
    pins = WIN / "native/prove/upstream.txt"
    expected = (WIN / "native/command/upstream.txt").read_text().splitlines()
    for old, line in (
        (
            "C2FAB01E080672A54BA3634A203D8919F1F95E1C693834431A3BF4BB59C11121 main.rt",
            expected[0],
        ),
        (
            "FE0EABE042530132EB7F8DFE5D4E576CB16C163A149CE882F3916B540B6F6736 the usage",
            expected[-1],
        ),
    ):
        replace_once(pins, old, line)
    subprocess.run(
        ["pwsh", "-NoProfile", "-File", HERE / "arm_proof.ps1", "-Win", WIN.resolve()],
        check=True,
    )
    source = WORK / "source"
    main = source / "rattle/rattle-prove.rt"
    shutil.copyfile(
        "compiler/cli/rattle/src/build/failure.rt", main.parent / "build.rt"
    )
    replace_once(main, "mod assembly;", "mod assembly;\nmod build;")
    replace_once(
        main,
        "    disk::remove_old_output(arguments.output)?;",
        """    let prepared = if matches!(arguments.step, Step::Verdict) {
        disk::remove_old_verdict_output(arguments.output)
    } else {
        disk::remove_old_output(arguments.output)
    };
    if let Err(error) = prepared {
        return finish_report(Err(build::Failure::from(error)), arguments.json_diagnostics);
    }""",
    )
    replace_once(
        main,
        "=> proofs::theorem(&arguments, &pool),",
        "=> finish_report(proofs::theorem(&arguments, &pool), arguments.json_diagnostics),",
    )
    command = (COMMAND / "source/rattle/rattle.rt").read_text(encoding="utf-8")
    begin = command.index("fn finish_report(")
    end = command.index("fn whole_programs_only(", begin)
    with main.open("ab") as file:
        file.write(("\n" + command[begin:end]).encode())
    tables = Path("compiler/backend/abi/tables")
    listing = subprocess.check_output(
        [
            checker,
            "nf",
            "--whole",
            "--no-cache",
            tables / "assembly/src/Print.antt",
            "text",
        ]
    )
    (WORK / "listing.rt").write_bytes(
        (tables / "listings/line.rt").read_bytes()
        + listing.replace(b'"', b"").replace(b"\r\n", b"\n")
    )
    libraries = logic(WORK)
    roots = {
        "compiler_source": source / "hash/lib.rt",
        "cli": source / "cli/lib.rt",
        "codegen": source / "codegen/lib.rt",
        "table_listings": WORK / "listing.rt",
        "logic_hashes": WORK / "logic-hashes/src/lib.rt",
    }
    shared = {}
    for line in (COMMAND / "manifest.txt").read_text(encoding="utf-8").splitlines():
        name, path, _, deps = line.split("|")
        shared[name] = (Path(path), deps)
    graph = {}
    for line in (WORK / "graph.txt").read_text(encoding="utf-8").splitlines():
        name, root, deps = line.split("|")
        if name in graph:
            raise ValueError(f"duplicate crate {name}")
        if name in roots:
            path = roots[name]
        elif name in shared and name not in ("driver", "tables"):
            path, other = shared[name]
            if other != deps:
                raise ValueError(f"changed shared dependencies for {name}")
        elif name == "rattle_prove":
            path = main
        else:
            if not root:
                raise ValueError(f"missing source for {name}")
            folder = WORK / "crates" / name
            shutil.copytree(Path(root).parent, folder)
            path = folder / Path(root).name
        if path.is_relative_to(WORK):
            text = path.read_text(encoding="utf-8")
            if "#![targets(" not in text:
                path.write_text(TARGET + "\n" + text, encoding="utf-8", newline="\n")
            elif TARGET not in text:
                replace_once(path, '#![targets("x86_64-linux")]', TARGET)
            if name == "driver":
                # The build driver was retargeted in the export. The proof
                # driver must keep checking the original Linux target.
                replace_once(
                    path.parent / "outputs.rt",
                    "TARGET: BuildTarget = BuildTarget::Arm64Windows;",
                    "TARGET: BuildTarget = BuildTarget::X64Linux;",
                )
        graph[name] = (path, deps.split(",") if deps else [])
    if len(graph) != 71 or list(graph)[-1] != "rattle_prove":
        raise ValueError("unexpected proof graph")
    return graph, libraries


def build(compiler, graph):
    words = [
        ",".join([f"{name}={path.as_posix()}", *deps])
        for name, (path, deps) in graph.items()
    ]
    output = WORK / "rattle-prove.exe"
    subprocess.run(
        [
            compiler,
            "build",
            "--unproved",
            "--threads",
            "4",
            "--crate-name",
            "rattle_prove",
            "--output",
            output.as_posix(),
            "--library-crates",
            LIBRARIES,
            *words,
        ],
        check=True,
    )
    needed = {"antt"}
    for name, (_, deps) in reversed(graph.items()):
        if name in needed:
            needed.update(deps)
    for name, (path, deps) in graph.items():
        if name not in needed:
            continue
        args = ["--crate-name", name, "--library-crates", LIBRARIES]
        for dep in deps:
            args.extend(
                [
                    "--interface",
                    WORK / f"{dep}.rti",
                    "--codegen-interface",
                    WORK / f"{dep}.rtc",
                ]
            )
        if name == "antt":
            args = ["shims", "--output", WORK / "shims.rs", *args]
        else:
            args = [
                "interface",
                "--output",
                WORK / f"{name}.rti",
                "--codegen-output",
                WORK / f"{name}.rtc",
                *args,
            ]
        subprocess.run([compiler, *args, path], check=True)
    return output.resolve()


def check_bindings(imports, exports):
    """Compare llvm-readobj reports for the command and adjacent DLL."""
    for report in (imports, exports):
        if report.splitlines().count("Format: COFF-ARM64") != 1:
            raise ValueError("expected one ARM64 image")
    blocks = re.findall(
        r"^Import \{\n  Name: antt\.dll\n(.*?)^\}", imports, re.MULTILINE | re.DOTALL
    )
    if len(blocks) != 1:
        raise ValueError("expected one antt.dll import")
    names = re.findall(r"^  Symbol: (\S+)", blocks[0], re.MULTILINE)
    available = set(re.findall(r"^  Name: (\S+)", exports, re.MULTILINE))
    if (
        not names
        or len(set(names)) != len(names)
        or any(
            not name.startswith("rattle_shim_") or name not in available
            for name in names
        )
    ):
        raise ValueError("invalid AnTT bindings")
    return len(names)


def run(root, checker):
    if os.name != "nt" or platform.machine().lower() != "arm64":
        raise SystemExit("requires Windows ARM64")
    os.chdir(root / "rattle")
    graph, libraries = project(checker)
    compiler = (COMMAND / "Rattle ARM64/rattle.exe").resolve(strict=True)
    program = build(compiler, graph)
    # Keep the facade at the original depth so its Cargo path dependencies resolve.
    host_project(WORK, proof_facade(Path("build/arm-proof")))
    subprocess.run(
        [
            "cargo",
            "build",
            "--locked",
            "-j",
            "4",
            "--manifest-path",
            (WORK / "Cargo.toml").resolve(),
            "--target-dir",
            (WORK / "target").resolve(),
        ],
        cwd="../antt",
        check=True,
    )
    dll = WORK / "antt.dll"
    shutil.copyfile(WORK / "target/debug/antt.dll", dll)
    imports = subprocess.check_output(
        ["llvm-readobj.exe", "--coff-imports", program], text=True
    )
    exports = subprocess.check_output(
        ["llvm-readobj.exe", "--coff-exports", dll], text=True
    )
    print("Checked", check_bindings(imports, exports), "AnTT imports", flush=True)
    arguments = ["--logic-hashes", (WORK / "logic.hashes").as_posix()]
    for name, path in libraries.items():
        arguments.extend(["--logic", f"{name}={path.as_posix()}"])
    checked = WORK / "core.logic"
    subprocess.run(
        [
            program,
            "logic",
            "--crate-name",
            "core",
            "--library-crates",
            "core",
            "--threads",
            "4",
            "--output",
            checked.as_posix(),
            *arguments,
        ],
        check=True,
    )
    test_contracts(program, WORK, arguments)
    output = WORK / "unsupported.contracts"
    reject(
        program,
        [
            "contracts",
            "--target",
            "aarch64-windows",
            "--crate-name",
            "sample",
            "--output",
            output.as_posix(),
            (WORK / "sample.rt").as_posix(),
        ],
        "unknown option `--target`",
        output,
        preserve=True,
    )
    print("Windows ARM64 proof host checked x86_64-linux contracts only")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("root", type=Path)
    parser.add_argument("checker", type=Path)
    args = parser.parse_args()
    run(args.root.resolve(strict=True), args.checker.resolve(strict=True))
