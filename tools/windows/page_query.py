# Copyright 2026 TOS Network
"""Instantiate the x64 VirtualQuery projection on Rattle fixture output."""

import shutil
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

HERE = Path(__file__).resolve().parent


def claims(i, row):
    size, base, length, start, allocation, status, kind, after, available, state = row
    return f"""
abbrev snapshot{i} : Transition
snapshot{i} = record {{
  base = {base};
  request = {size};
  length = {length};
  available = {available};
  positive = omega;
  aligned = refl;
  nonempty = omega;
  rounded = refl;
  covers = omega;
  released = omega;
  fits = omega;
}}

before{i} : ({start} ≡ snapshot{i}.base)
    × (owner 48 ({status} % 4294967296) {allocation} ≡ snapshot{i}.base)
    × ({status} % 4294967296 ≡ 4096) × ({status} / 4294967296 ≡ 4)
    × (◌≡◌ {{A = ℕ}} {kind} 131072)
before{i} = (refl, refl, refl, refl, refl)

after{i} : (unknown : ℕ) → ({after} ≡ snapshot{i}.base)
    × (◌≡◌ {{A = ℕ}} {state} 65536) × (owner 48 {state} unknown ≡ 0)
    × (snapshot{i}.available % 4096 ≡ 0)
after{i} unknown = (refl, refl, refl, refl)
"""


def verify(checker, samples, *, capture=False):
    if not samples:
        raise ValueError("missing page observations")
    with TemporaryDirectory(dir=HERE) as directory:
        root = Path(directory)
        manifest = "antt-project.json"
        shutil.copyfile(HERE / "mapping" / manifest, root / manifest)
        src = root / "src"
        src.mkdir()
        model = (HERE / "page_query.antt").read_text(encoding="utf-8")
        model += "".join(claims(i, row) for i, row in enumerate(samples))
        (src / "Lib.antt").write_text(model, encoding="utf-8", newline="\n")
        subprocess.run(
            [checker, "check", "--no-cache", "-j", "3", src],
            check=True,
            capture_output=capture,
        )
