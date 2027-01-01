# Copyright 2026 TOS Network
"""Check the standard library, heap density, loopback and unnamed stream pairs."""

import argparse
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
        "long",
        "options",
    ):
        if name == "stream_pair":
            source = Path("../tools/windows/stream_pair.rt")
            expected = ["stream pairs passed"]
        elif name == "file_links":
            source = Path("../tools/windows/file_links.rt")
            expected = ["file links passed"]
        elif name in ("long", "rebuild"):
            subdir = "paths" if name == "long" else "pointers/heap"
            source = copy_case(
                Path(f"tests/library/{subdir}/{name}.rt"), sources / name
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
                    [output.resolve(), directory]
                    if name == "long"
                    else [output.resolve()],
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
                raise ValueError(f"{output}: {run!r}")
            print(output, "library checks passed", flush=True)


def check_observations(output):
    rows = []
    lines = output.splitlines()
    for size, line in zip((2097135, 2097136, 4194303, 4194304), lines, strict=True):
        if not re.fullmatch(rb"[0-9]{1,20}( [0-9]{1,20}){9}", line):
            raise ValueError(line)
        row = tuple(map(int, line.split()))
        (
            observed,
            base,
            length,
            start,
            allocation,
            status,
            kind,
            after,
            available,
            state,
        ) = row
        if (
            observed != size
            or length != ((size + 4095) & ~4095)
            or not 0 < base <= 2**64 - length
            or base % 65536
            or (start, allocation, status, kind)
            != (base, base, (4 << 32) + 4096, 131072)
            or after != base
            or state != 65536
            or not length <= available <= 2**64 - base
            or available % 4096
        ):
            raise ValueError(line)
        rows.append(row)
    return rows


def check_pages(compiler, work, libs, checker):
    from check_mapping import check
    from page_query import verify

    images = []
    samples = []
    name = "page_observation"
    inputs = [*libs, f"{name}=../tools/windows/{name}.rt,core,std"]
    for level in LEVELS:
        image = work / f"{name}-{level}.exe"
        compile_program(
            compiler,
            image,
            inputs,
            name,
            level,
            4,
            dll=Path("kernel32.dll:VirtualQuery"),
        )
        images.append(image)
    check(checker, images, heap=Path("compiler/backend/runtime_windows/src/blobs.rt"))
    for image in images:
        result = subprocess.run(
            [image.resolve()], timeout=60, capture_output=True, check=True
        )
        if result.stderr:
            raise ValueError(result.stderr)
        samples.extend(check_observations(result.stdout))
        print(image, "four page mapping and release checks passed", flush=True)
    verify(checker, samples)


def run(checker):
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
    check_pages(compiler, work, libs, checker)
    with TemporaryDirectory(dir=work) as sources:
        check_library_cases(compiler, work, libs, Path(sources))
    for fixture in ("everyday", "soak"):
        inputs = [*libs, f"{fixture}=tests/windows/{fixture}/src/main.rt,core,std"]
        for level in LEVELS:
            output = work / f"{fixture}-{level}.exe"
            compile_program(compiler, output, inputs, fixture, level, 4)
            exercise(output, fixture)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--antt", type=Path, required=True)
    run(parser.parse_args().antt.resolve(strict=True))
