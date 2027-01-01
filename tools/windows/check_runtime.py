# Copyright 2026 TOS Network
"""Check the standard library and localhost stress fixtures from proposal 1704."""

import os
import re
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from bootstrap import LEVELS, LIBRARIES, ROOT, compile_program, graph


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
    for fixture in ("everyday", "soak"):
        inputs = [*libs, f"{fixture}=tests/windows/{fixture}/src/main.rt,core,std"]
        for level in LEVELS:
            output = work / f"{fixture}-{level}.exe"
            compile_program(compiler, output, inputs, fixture, level, 4)
            exercise(output, fixture)


if __name__ == "__main__":
    run()
