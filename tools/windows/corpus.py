# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
"""Measure Linux and Windows behavior of the same standalone Rattle programs."""

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

LIBRARIES = {
    "core": (),
    "os": ("core",),
    "access": ("core", "os"),
    "global": ("core",),
    "alloc": ("core", "global"),
    "heap": ("core", "access", "os"),
    "std": ("core", "access", "alloc", "global", "heap", "os"),
}
NAMES = ",".join(LIBRARIES)
TARGETS = b'#![targets("x86_64-linux", "x86_64-windows")]\n'
LEVELS = {"baseline": "--baseline", "O3": "-O3"}
GROUPS = ("library", "first_programs", "language", "panic", "dialect")


def inputs_hash(directories):
    # Both hosts see the file contents, even when a checkout uses symlinks.
    rows = []
    for root in directories:
        for directory, _, names in os.walk(root, followlinks=True):
            for name in names:
                path = Path(directory) / name
                rows.append(
                    (
                        path.relative_to(root.parent).as_posix(),
                        hashlib.sha256(path.read_bytes()).hexdigest(),
                    )
                )
    return hashlib.sha256(json.dumps(sorted(rows)).encode()).hexdigest()


def prepare(compiler, root, target):
    inputs = []
    for name, deps in LIBRARIES.items():
        source = f"library/{name}/src/lib.rt"
        stem = (root / name).as_posix()
        flags = [
            "--target",
            target,
            "--threads",
            "4",
            "--crate-name",
            name,
            "--library-crates",
            NAMES,
        ]
        for dep in deps:
            prefix = (root / dep).as_posix()
            flags.extend(
                ["--interface", prefix + ".rti", "--codegen-interface", prefix + ".rtc"]
            )
        for step, options in [
            (
                "interface",
                ["--output", stem + ".rti", "--codegen-output", stem + ".rtc"],
            ),
            ("bodies", ["--output", stem + ".rtb"]),
            ("object", ["--baseline", "--output", stem + ".rto"]),
        ]:
            subprocess.run(
                [compiler, step, *flags, *options, source], check=True, timeout=300
            )
        inputs.append(f"{name}={stem}.rti")
    return inputs


def cases():
    # Keep the discovery and naming convention of 5cb489f86 conformance.sh.
    seen = set()
    for group in GROUPS:
        for src in sorted(
            (Path("tests") / group).rglob("*.rt"), key=lambda p: p.as_posix()
        ):
            if not re.search(rb"^(pub )?fn main", src.read_bytes(), re.MULTILINE):
                continue
            relative = src.relative_to("tests").with_suffix("").as_posix()
            name = re.sub(r"[/.-]", "_", relative.removesuffix("/src/main"))
            if name in seen or not name.isidentifier():
                raise ValueError(name)
            seen.add(name)
            yield name, src


def copy_case(src, dest):
    shutil.copytree(src.parent, dest)
    path = dest / src.name
    data = path.read_bytes()
    if not re.search(rb"^#!\[targets", data, re.MULTILINE):
        start = re.search(
            rb"^(#!\[|use |fn |pub |mod |#\[|const |struct |impl )", data, re.MULTILINE
        )
        if not start:
            raise ValueError(src)
        data = data[: start.start()] + TARGETS + data[start.start() :]
        path.write_bytes(data)
    return path


def network_details(name, run):
    # Only expose numeric error codes and the fixed-format options transcript.
    if name not in (
        "library_net_options",
        "library_net_sockets",
        "library_net_threads",
    ):
        return {}
    fields = {}
    error = re.search(rb"Os \{ code: (-?[0-9]{1,10}),", run.stderr)
    if error:
        fields["os_error"] = int(error[1])
    if (
        name == "library_net_options"
        and len(run.stdout) <= 256
        and re.fullmatch(rb"(?:[0-9 \r\n\[\]]|true|false)+", run.stdout)
    ):
        fields["options_output"] = run.stdout.decode("ascii")
    return fields


def observe(image, work, windows, *, name=None, directory_arg=False):
    cmd = (
        [image.resolve()]
        if windows
        else [
            "bwrap",
            "--unshare-all",
            "--die-with-parent",
            "--new-session",
            "--dev",
            "/dev",
            "--proc",
            "/proc",
            "--tmpfs",
            "/tmp",
            "--dir",
            "/work",
            "--chdir",
            "/work",
            "--ro-bind",
            image.resolve(),
            "/app",
            "--clearenv",
            "/app",
        ]
    )
    work.mkdir()
    if directory_arg:
        cmd.append(str(work.resolve()) if windows else "/work")
    try:
        run = subprocess.run(
            cmd,
            cwd=work,
            env={
                key: os.environ[key]
                for key in ("SystemRoot", "WINDIR", "TEMP", "TMP")
                if key in os.environ
            }
            if windows
            else None,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            check=False,
            timeout=60,
        )
    except subprocess.TimeoutExpired:
        return {"status": "timeout"}
    if not windows and run.stderr.startswith(b"bwrap:"):
        raise RuntimeError(run.stderr[:512])
    return {
        "status": "ran",
        "exit": run.returncode,
        "stdout": hashlib.sha256(run.stdout).hexdigest(),
        "bytes": len(run.stdout),
        **network_details(name, run),
    }


def source_error(message):
    # The CLI also uses exit 1 for host failures. Require a source location
    # or the specific entry point diagnostic emitted without a span.
    return bool(
        re.search(rb"(?m)^error: .+", message)
        and (
            re.search(rb"(?m)^ *--> .+:[0-9]+:[0-9]+", message)
            or re.search(
                rb"(?m)^error: `[a-zA-Z_0-9]+::main` must be defined in the crate's root,",
                message,
            )
        )
    )


def evaluate(compiler, libs, target, level, name, path, root):
    image = root / (level + ".exe")
    result = subprocess.run(
        [
            compiler,
            "build",
            "--unproved",
            LEVELS[level],
            "--threads",
            "4",
            "--target",
            target,
            "--crate-name",
            name,
            "--output",
            image.as_posix(),
            "--library-crates",
            NAMES,
            *libs,
            f"{name}={path.as_posix()},core,std",
        ],
        check=False,
        timeout=180,
        capture_output=True,
    )
    if result.returncode:
        if result.returncode != 1 or image.exists() or not source_error(result.stderr):
            raise RuntimeError((name, result.returncode, result.stderr[:500]))
        return {
            "status": "rejected",
            "diagnostic": result.stderr.decode(errors="replace")[:300],
        }
    return observe(image, root / (level + "-run"), os.name == "nt", name=name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("compiler", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    if platform.machine().lower() not in (
        "amd64",
        "x86_64",
    ) or platform.system() not in ("Linux", "Windows"):
        raise SystemExit("requires x64 Windows or Linux")
    target = "x86_64-windows" if os.name == "nt" else "x86_64-linux"
    with (
        args.report.open("x", encoding="utf-8", newline="\n") as log,
        TemporaryDirectory(dir="build") as td,
    ):
        root = Path(td)
        libs = prepare(args.compiler, root, target)
        library = inputs_hash([Path("library") / name for name in LIBRARIES])
        for name, src in cases():
            with TemporaryDirectory(dir=root) as folder:
                path = copy_case(src, Path(folder) / "src")
                source_hash = inputs_hash([path.parent])
                for level in LEVELS:
                    item = evaluate(
                        args.compiler, libs, target, level, name, path, Path(folder)
                    )
                    item.update(
                        name=name,
                        source=src.as_posix(),
                        level=level,
                        target=target,
                        inputs=source_hash,
                        library=library,
                    )
                    print(json.dumps(item), file=log, flush=True)
                    public = {k: v for k, v in item.items() if k != "diagnostic"}
                    print("RATTLE_CORPUS", json.dumps(public), flush=True)


if __name__ == "__main__":
    main()
