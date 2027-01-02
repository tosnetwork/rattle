# Copyright 2026 TOS Network
"""Generate the foreign interface used by the Windows contract checker."""

import argparse
import os
import shutil
import subprocess
from pathlib import Path

from acceptance import reject
from bootstrap import LIBRARIES, ROOT, TARGET, compile_program, graph, source_inputs
from logic import logic


def write_shims(compiler, work):
    work.mkdir(parents=True)
    for key, path, deps in graph(work, root="compiler/antt", proofs=True):
        args = [
            "--crate-name",
            key,
            "--library-crates",
            LIBRARIES,
            "--target",
            TARGET,
            "--unchecked-targets",
        ]
        for dep in deps:
            args.extend(
                [
                    "--interface",
                    work / f"{dep}.rti",
                    "--codegen-interface",
                    work / f"{dep}.rtc",
                ]
            )
        if key == "antt":
            args = ["shims", "--output", work / "shims.rs", *args]
        else:
            args = [
                "interface",
                "--output",
                work / f"{key}.rti",
                "--codegen-output",
                work / f"{key}.rtc",
                *args,
            ]
        print("Generating", key, flush=True)
        subprocess.run([compiler, *args, path], check=True)


def host_project(work, facade):
    # Link only the generated C ABI wrappers. Rust owns all opaque Boxes.
    relative = Path(os.path.relpath(facade, work)).as_posix()
    (work / "Cargo.toml").write_text(
        f"""[package]
name = "windows-proof-host"
version = "0.0.0"
edition = "2024"
publish = false

[lib]
name = "antt"
path = "shims.rs"
crate-type = ["cdylib"]

[dependencies]
antt-facade = {{ path = "{relative}" }}

[profile.dev]
debug = 0

[profile.release]
overflow-checks = true
package.antt-appendvec.debug-assertions = true
""",
        encoding="utf-8",
        newline="\n",
    )
    lock = (facade / "Cargo.lock").read_bytes()
    (work / "Cargo.lock").write_bytes(
        lock
        + b"""
[[package]]
name = "windows-proof-host"
version = "0.0.0"
dependencies = [
 "antt-facade",
]
"""
    )


def proof_inputs(work, bootstrap):
    shutil.copytree("compiler/cli/rattle/src", work / "src")
    shutil.copytree(bootstrap / "listings", work / "listings")
    main = work / "src/main.rt"
    source = main.read_text(encoding="utf-8")
    marker = "    let arguments = Arguments::parse(&words)?;"
    if source.count(marker) != 1:
        raise ValueError("unexpected proof command")
    guard = """
    if arguments.target_os != driver::TargetOs::Linux || arguments.is_arm64 || !arguments.checks_targets {
        return Err(String::from("error: this proof host checks only x86_64-linux contracts"));
    }
    if !matches!(arguments.step, Step::Interface | Step::Logic | Step::Contracts | Step::Theorem | Step::Typing) {
        return Err(String::from("error: this proof host cannot issue an executable verdict"));
    }
"""
    main.write_text(
        source.replace(marker, marker + guard), encoding="utf-8", newline="\n"
    )
    return source_inputs(work, graph(work, proofs=True))


def proof_facade(work):
    # Keep the facade at the same directory depth for Cargo path dependencies.
    # Follow proposal 1659 (8d3ca7598, native/prove/Prover.ps1) for the
    # Windows proof process only. Reserve address space, commit on demand.
    src = Path("compiler/antt-facade")
    dest = work.with_name("windows-proof-facade")
    shutil.copytree(src / "src", dest / "src")
    for name in ("Cargo.toml", "Cargo.lock"):
        shutil.copyfile(src / name, dest / name)
    path = dest / "src/check.rs"
    text = path.read_text(encoding="utf-8")
    marker = "        ..CheckOptions::on(stack)"
    if text.count(marker) != 1:
        raise ValueError("unexpected proof facade options")
    limits = """        limits: antt_terms::store::Limits::on(stack)
            .with_arena(antt_terms::syntax::ArenaCapacity::LARGE),
"""
    path.write_text(
        text.replace(marker, limits + marker), encoding="utf-8", newline="\n"
    )
    return dest


def build_host():
    os.chdir(ROOT)
    bootstrap = Path("build/windows-native")
    compiler = (bootstrap / "stage3.exe").resolve(strict=True)
    work = Path("build/proof-host")
    write_shims(compiler, work)
    host_project(work, proof_facade(work))
    manifest = (work / "Cargo.toml").resolve()
    subprocess.run(
        [
            "cargo",
            "build",
            "--locked",
            "-j",
            "4",
            "--manifest-path",
            manifest,
            "--target-dir",
            (work / "target").resolve(),
        ],
        cwd="../antt",
        check=True,
    )
    dll = work / "antt.dll"
    shutil.copyfile(work / "target/debug/antt.dll", dll)
    libraries = logic(work)
    inputs = proof_inputs(work, bootstrap)
    output = work / "rattle-prove.exe"
    compile_program(compiler, output, inputs, "rattle", "dev", 4, dll=dll)
    return output, libraries


def test_contracts(compiler, work, arguments, *, on_checked=None):
    source = work / "sample.rt"
    spec = work / "spec.antt"
    proof = work / "proof.antt"
    contracts = work / "sample.contracts"
    theorem = work / "sample.theorem"
    good = """from RattleGenerated.Prelude use ThisTarget
mod proofs ⦃this_target : ThisTarget⦄ where
from Rattle.sample.crate.needs use get-returns-goal
pub get-returns {𝓁} : get-returns-goal {𝓁}
get-returns known = grind_qf
"""
    proof.write_bytes(good.encode())
    specification = Path(__file__).with_name("return_spec.antt").read_bytes()
    spec.write_bytes(specification)

    def program(value):
        source.write_bytes(
            f"pub fn get() -> u8 ensures {{ result ≡ specs.expected }} {{ {value} }}\n".encode()
        )

    def step(name, output, extra, diagnostic=None):
        args = [
            name,
            "--crate-name",
            "sample",
            "--library-crates",
            "core",
            "--threads",
            "4",
            "--output",
            output.as_posix(),
            *arguments,
            "--checked-logic",
            (work / "core.logic").as_posix(),
            *extra,
            source.as_posix(),
        ]
        if diagnostic:
            reject(compiler, args, diagnostic, output, preserve=False)
        else:
            subprocess.run([compiler, *args], check=True)
            if not output.stat().st_size:
                raise ValueError(f"empty {output}")
            print("Checked", name, flush=True)

    specs = ["--antt", f"Lib.antt={spec.as_posix()}"]
    proofs = [
        "--contracts",
        contracts.as_posix(),
        "--antt",
        f"Lib.antt={proof.as_posix()}",
    ]
    program(3)
    checked_source = source.read_bytes()
    step("contracts", contracts, specs)
    step("theorem", theorem, proofs)
    if on_checked is not None:
        if source.read_bytes() != checked_source or spec.read_bytes() != specification:
            raise ValueError("return fixture changed during contract verification")
        on_checked(work, checked_source, specification)
    proof.write_bytes(good.replace("grind_qf", "?missing").encode())
    step("theorem", theorem, proofs, "hole")
    proof.write_bytes(good.encode())
    original = spec.read_bytes()
    spec.write_bytes(original.replace(b"expected = 3", b"expected = 7"))
    step("theorem", theorem, proofs, "out of date")
    spec.write_bytes(original)
    program(9)
    step("theorem", theorem, proofs, "out of date")
    step("contracts", contracts, specs)
    step("theorem", theorem, proofs, "the goal does not follow")


def main():
    if os.name != "nt":
        raise SystemExit("Windows host required")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--winuser-exit", type=Path, metavar="REPOSITORY")
    parser.add_argument("--win-call", type=Path, metavar="FOUNDATION")
    options = parser.parse_args()
    repository = options.winuser_exit
    if options.win_call is not None:
        if repository is None:
            parser.error("--win-call requires --winuser-exit")
        options.win_call = options.win_call.resolve(strict=True)
    if repository is not None:
        repository = repository.resolve(strict=True)
    compiler, libraries = build_host()
    work = compiler.parent
    arguments = ["--logic-hashes", (work / "logic.hashes").as_posix()]
    for name, root in libraries.items():
        arguments.extend(["--logic", f"{name}={root.as_posix()}"])
    print("Checking x86_64-linux logic on Windows", flush=True)
    checked = work / "core.logic"
    subprocess.run(
        [
            compiler.resolve(),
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
    from return_sample import exercise

    test_contracts(
        compiler.resolve(),
        work,
        arguments,
        on_checked=lambda directory, source, spec: exercise(
            directory, source, spec, repository=repository, win_call=options.win_call
        ),
    )
    output = work / "unsupported.contracts"
    reject(
        compiler.resolve(),
        [
            "contracts",
            "--target",
            TARGET,
            "--crate-name",
            "sample",
            "--output",
            output.as_posix(),
            (work / "sample.rt").as_posix(),
        ],
        "this proof host checks only x86_64-linux contracts",
        output,
        preserve=True,
    )
    print("Checked Linux-target contracts on Windows. No Windows program verdict.")


if __name__ == "__main__":
    main()
