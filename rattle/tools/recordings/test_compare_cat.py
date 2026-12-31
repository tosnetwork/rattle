# Copyright 2026 TOS Network
"""Linux integration check for the strace comparison helper."""

import os
import select
import subprocess
import tempfile
import unittest
from pathlib import Path

from compare_cat import capture


class CaptureTest(unittest.TestCase):
    def test_timeout_stops_tracee(self):
        with tempfile.TemporaryDirectory() as work:
            sleeper = Path(work) / "sleeper"
            fifo = sleeper.with_suffix(".fifo")
            os.mkfifo(fifo)
            # Only the tracee holds the writing end, including after exec.
            sleeper.write_text(
                '#!/bin/sh\nexec 3>"$0.fifo"\n: > "$0.ready"\nexec sleep 5\n'
            )
            sleeper.chmod(0o700)
            fd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
            try:
                with self.assertRaises(subprocess.TimeoutExpired):
                    capture(sleeper, "empty", b"", Path(work) / "trace", timeout=1)
                self.assertTrue(sleeper.with_suffix(".ready").exists())
                poll = select.poll()
                poll.register(fd, select.POLLHUP)
                self.assertEqual(
                    poll.poll(1000), [(fd, select.POLLHUP)], "tracee survived timeout"
                )
            finally:
                os.close(fd)


if __name__ == "__main__":
    unittest.main()
