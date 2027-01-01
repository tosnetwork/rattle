# Copyright 2026 TOS Network
"""One sandboxed invocation. Keep RSS sampling out of timing runs."""

import json
import os
import resource
import subprocess
import sys
import time
from pathlib import Path


def run(command, memory):
    peak = samples = 0
    cpus = sorted(os.sched_getaffinity(0))
    if len(cpus) < 2:
        sys.exit("provide a separate CPU for the RSS observer")

    def pin_worker():
        os.sched_setaffinity(0, {cpus[-1]})

    if memory:
        os.sched_setaffinity(0, {cpus[0]})
    else:
        pin_worker()
    with open("out", "wb") as out, open("err", "wb") as err:
        start = time.perf_counter_ns()
        with subprocess.Popen(
            command,
            stdout=out,
            stderr=err,
            # This isolated worker is single-threaded. Pin before exec so even
            # a very short emitter run can be observed on the second CPU.
            preexec_fn=pin_worker if memory else None,  # noqa: PLW1509
        ) as child:
            if memory:
                rollup = Path(f"/proc/{child.pid}/smaps_rollup")
                while child.poll() is None:
                    try:
                        data = rollup.read_text()
                    except (FileNotFoundError, ProcessLookupError):
                        break
                    for line in data.splitlines():
                        if line.startswith("Rss:"):
                            peak = max(peak, int(line.split()[1]))
                            samples += 1
                            break
                    if samples >= 32:
                        time.sleep(0.001)
            status = child.wait()
        duration = time.perf_counter_ns() - start
    if status:
        sys.exit(f"{command[0]} exited {status}: {Path('err').read_bytes()[-300:]!r}")
    print(
        json.dumps(
            {
                "ns": None if memory else duration,
                "rss_kib": peak or None,
                "samples": samples,
            }
        )
    )


if __name__ == "__main__":
    if sys.argv[1] == "program":
        resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
        with open("out", "wb") as out, open("err", "wb") as err:
            result = subprocess.run(sys.argv[2:], stdout=out, stderr=err, check=False)
            print(json.dumps({"status": result.returncode}))
    else:
        run(sys.argv[2:], sys.argv[1] == "rss")
