# Copyright 2026 TOS Network
"""Link the probe with the optimized artifacts of the locked Cargo build."""

import argparse
import json
import subprocess
from pathlib import Path


def build(log, output, *, rustflags=(), missing=False):
    dirs = set()
    meters = set()
    readers = set()
    for line in log.read_text().splitlines():
        artifact = json.loads(line)
        if artifact["reason"] != "compiler-artifact":
            continue
        for name in artifact["filenames"]:
            path = Path(name)
            if path.suffix != ".rlib":
                continue
            dirs.add(path.parent)
            if artifact["target"]["name"] == "antt_meter":
                if artifact["profile"]["opt_level"] != "3":
                    raise ValueError("expected optimized antt-meter")
                meters.add(path)
                source = Path(artifact["target"]["src_path"])
            if artifact["target"]["name"] == "antt_process_sys":
                readers.add(path)
    (meter,) = meters
    cmd = ["rustc", "--edition=2024", "-O", "-Dwarnings"]
    for d in sorted(dirs):
        cmd += ["-L", f"dependency={d}"]
    if missing:
        (reader,) = readers
        # Keep resident() intact for the probe itself. Only the watcher's first
        # two samples are missing. The real OS must supply the later crossing.
        original = source.read_text()
        call = "run_measuring(thread, limit, over, work, resident, || {"
        if original.count(call) != 1:
            raise ValueError("unexpected meter entry point")
        replacement = """let mut samples = [None, None].into_iter();
    run_measuring(thread, limit, over, work, || samples.next().unwrap_or_else(resident), || {"""
        copy = output.with_suffix(".rs")
        copy.write_text(original.replace(call, replacement))
        meter = output.with_name("libantt_meter_recovery.rlib")
        subprocess.run(
            [
                *cmd,
                *(f for f in rustflags if f != "--emit=obj"),
                "--crate-type=rlib",
                "--crate-name=antt_meter",
                "--extern",
                f"antt_process_sys={reader}",
                copy,
                "-o",
                meter,
            ],
            check=True,
        )
    subprocess.run(
        [
            *cmd,
            *rustflags,
            # Consume release bitcode in rustc before calling the system linker.
            "-Clto=fat",
            "--extern",
            f"antt_meter={meter}",
            str(Path(__file__).with_name("meter.rs")),
            "-o",
            output,
        ],
        check=True,
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--missing", action="store_true")
    args = parser.parse_args()
    build(args.log, args.output, missing=args.missing)
