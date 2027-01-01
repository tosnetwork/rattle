# Copyright 2026 TOS Network
"""Check the standard library, heap density, loopback and unnamed stream pairs."""

import os
import re
import socket
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from bootstrap import LEVELS, LIBRARIES, ROOT, compile_program, graph
from corpus import copy_case


def exercise(program, fixture):
    env = dict(os.environ, RATTLE_TEST="value 7")
    env.pop("RATTLE_NOT_SET", None)
    with TemporaryDirectory(prefix="rattle test 文件 ") as directory:
        args = ["two words", "căsuță"] if fixture == "everyday" else ["5"]
        run = subprocess.run(
            [program.resolve(), *args],
            cwd=directory,
            env=env,
            timeout=120,
            capture_output=True,
            check=False,
        )
        lines = run.stdout.decode("utf-8").splitlines()
        if run.returncode or run.stderr:
            raise ValueError(f"{program}: {run!r}")
        if fixture == "everyday":
            expected = (
                (ROOT / "tests/windows/everyday/expected.txt")
                .read_text(encoding="utf-8")
                .splitlines()
            )
            if len(expected) != 17 or lines != expected:
                raise ValueError(lines)
            panic = subprocess.run(
                [program.resolve(), "panic"],
                cwd=directory,
                env=env,
                timeout=30,
                capture_output=True,
                check=False,
            )
            if (
                panic.returncode != 101
                or panic.stdout
                or not panic.stderr.splitlines()
                or panic.stderr.splitlines()[-1] != b"asked to panic"
            ):
                raise ValueError(f"{program}: {panic!r}")
            print(program, "17 checks passed, panic exited 101", flush=True)
        elif len(lines) != 1 or not re.fullmatch(
            r"[1-9][0-9]* rounds in [0-9]+ s, 0 failures", lines[0]
        ):
            raise ValueError(lines)
        else:
            print(program, lines[0], flush=True)


def check_library_cases(compiler, work, libs, sources):
    for name in (
        "threads",
        "sockets",
        "stream_pair",
        "rebuild",
        "file_links",
        "options",
    ):
        if name == "stream_pair":
            source = Path("../tools/windows/stream_pair.rt")
            expected = ["stream pairs passed"]
        elif name == "file_links":
            source = Path("../tools/windows/file_links.rt")
            expected = ["file links passed"]
        elif name == "rebuild":
            source = copy_case(
                Path("tests/library/pointers/heap/rebuild.rt"), sources / name
            )
            expected = (
                source.with_suffix(".stdout").read_text(encoding="utf-8").splitlines()
            )
        else:
            source = copy_case(Path(f"tests/library/net/{name}.rt"), sources / name)
            suffix = ".stdout" if name == "options" else ".output"
            expected = (
                source.with_suffix(suffix).read_text(encoding="utf-8").splitlines()
            )
            if name == "options":
                # The initial unicast TTL is a host setting. Check it against
                # Winsock and keep every other line of the original oracle.
                if expected[0] != "64 1":
                    raise ValueError("unexpected initial TTL fixture")
                with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as udp:
                    udp.bind(("127.0.0.1", 0))
                    ttl = udp.getsockopt(socket.IPPROTO_IP, socket.IP_TTL)
                expected[0] = f"{ttl} 1"
        for level in LEVELS:
            output = work / f"library-{name}-{level}.exe"
            inputs = [*libs, f"{name}={source.as_posix()},core,std"]
            compile_program(compiler, output, inputs, name, level, 4)
            with TemporaryDirectory() as directory:
                run = subprocess.run(
                    [output.resolve()],
                    cwd=directory,
                    timeout=120,
                    capture_output=True,
                    check=False,
                )
            if (
                run.returncode
                or run.stderr
                or run.stdout.decode("utf-8").splitlines() != expected
            ):
                if name == "options":
                    trace_options(compiler, work, libs, sources)
                raise ValueError(f"{output}: {run!r}")
            print(output, "library checks passed", flush=True)


def trace_options(compiler, work, libs, sources):
    source = copy_case(Path("tests/library/net/options.rt"), sources / "options-trace")
    original = source.read_text(encoding="utf-8")
    for trace in (False, True):
        if trace:
            marked = []
            for number, line in enumerate(original.splitlines(), 1):
                if "?" in line and not line.strip().startswith("//"):
                    marked.append(f'    println!("attempt line {number}");')
                marked.append(line)
            source.write_text(
                "\n".join(marked).replace(
                    'println!("{}", group_v4().is_ok());',
                    'println!("{:?}", group_v4());',
                )
                + "\n",
                encoding="utf-8",
            )
        inputs = [*libs, f"options={source.as_posix()},core,std"]
        for level in LEVELS:
            output = work / f"options-{level}-{trace}.exe"
            compile_program(compiler, output, inputs, "options", level, 4)
            with TemporaryDirectory() as directory:
                result = subprocess.run(
                    [output.resolve()],
                    cwd=directory,
                    timeout=30,
                    capture_output=True,
                    check=True,
                )
            print(output, result.stdout, result.stderr, flush=True)


def run():
    if os.name != "nt":
        raise SystemExit("Windows required")
    os.chdir(ROOT)
    work = Path("build/windows-native")
    compiler = (work / "stage3.exe").resolve(strict=True)
    libs = [
        f"{key}={','.join([path.as_posix(), *deps])}"
        for key, path, deps in graph(work)
        if key in LIBRARIES.split(",")
    ]
    with TemporaryDirectory(dir=work) as sources:
        check_library_cases(compiler, work, libs, Path(sources))
    for fixture in ("everyday", "soak"):
        inputs = [*libs, f"{fixture}=tests/windows/{fixture}/src/main.rt,core,std"]
        for level in LEVELS:
            output = work / f"{fixture}-{level}.exe"
            compile_program(compiler, output, inputs, fixture, level, 4)
            exercise(output, fixture)


if __name__ == "__main__":
    run()
