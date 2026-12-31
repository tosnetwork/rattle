# Copyright 2026 TOS Network
"""Linux integration checks for the strace comparison helper."""

import os
import select
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from compare_cat import capture


class CaptureTest(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.sleeper = Path(work.name) / "sleeper"
        fifo = self.sleeper.with_suffix(".fifo")
        os.mkfifo(fifo)
        # Only the tracee holds the writing end, including after exec.
        self.sleeper.write_text(
            '#!/bin/sh\nexec 3>"$0.fifo"\nprintf R >&3\nexec sleep 8\n'
        )
        self.sleeper.chmod(0o700)
        self.fd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK)
        self.addCleanup(os.close, self.fd)

    def wait_for_exit(self):
        poll = select.poll()
        poll.register(self.fd, select.POLLHUP)
        self.assertEqual(
            poll.poll(1000), [(self.fd, select.POLLHUP)], "tracee survived"
        )

    def test_timeout_stops_tracee(self):
        trace = self.sleeper.with_suffix(".trace")
        with self.assertRaises(subprocess.TimeoutExpired):
            capture(self.sleeper, "empty", b"", trace, timeout=1)
        self.assertEqual(os.read(self.fd, 1), b"R")
        self.wait_for_exit()

    def check_signal(self, sig):
        script = Path(__file__).with_name("compare_cat.py")
        with subprocess.Popen(
            [sys.executable, "-B", script, self.sleeper], stdout=subprocess.DEVNULL
        ) as process:
            try:
                self.assertTrue(select.select([self.fd], [], [], 5)[0])
                self.assertEqual(os.read(self.fd, 1), b"R")
                process.send_signal(sig)
                code = process.wait(timeout=3)
                self.wait_for_exit()
                self.assertEqual(code, 128 + sig)
            finally:
                if process.poll() is None:
                    process.kill()

    def test_terminate_stops_tracee(self):
        self.check_signal(signal.SIGTERM)

    def test_hangup_stops_tracee(self):
        self.check_signal(signal.SIGHUP)


if __name__ == "__main__":
    unittest.main()
