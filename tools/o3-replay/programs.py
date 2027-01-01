# Copyright 2026 TOS Network
"""Run the original O3 executable corpus before and after load simplification."""

import argparse
import tempfile
from pathlib import Path

from build import O3, digest
from replay import EXPECTED, require, sample, verify_build


def check_program(box, binary, golden):
    status = golden.with_suffix(".status")
    expected = int(status.read_text()) if status.exists() else 0
    require(binary.is_file() and not binary.is_symlink(), binary)
    require(digest(binary) == EXPECTED["programs"][binary.name], binary)
    binary.chmod(0o755)
    observed = sample(box.parent, box, [binary], "program")
    require(
        observed["status"] == expected
        and (box / "out").read_bytes() == golden.read_bytes(),
        binary,
    )
    return (box / "err").read_bytes()


def check(folder):
    verify_build(folder)
    suite = folder / "tree/rattle" / O3 / "tests/runs"
    files = {p.stem: p for p in (suite / "runs").glob("*.stdout")}
    require(
        len(files) == 20 and files.keys() == EXPECTED["programs"].keys(),
        "missing programs",
    )
    errors = {}
    for arm in ("base", "loads"):
        with tempfile.TemporaryDirectory(dir=folder) as tmp:
            box = Path(tmp)
            outputs = box / "outputs"
            outputs.mkdir()
            sample(folder, box, [folder / f"{arm}-runs", outputs], "check")
            require(
                (box / "out").read_bytes() == (suite / "stdout").read_bytes(),
                "driver output",
            )
            require(
                (box / "err").read_bytes() == b"compiled 1808 declined 28\n",
                "driver counts",
            )
            require(
                {p.name for p in outputs.iterdir()} == files.keys(), "driver file list"
            )
            for name, golden in sorted(files.items()):
                err = check_program(box, outputs / name, golden)
                require(errors.setdefault(name, err) == err, name)
            print(arm, len(files), "images, outputs and statuses verified")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path", type=Path)
    check(parser.parse_args().path.resolve())
