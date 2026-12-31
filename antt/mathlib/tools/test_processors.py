# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0

"""Worker limits in both standalone Mathlib tools."""

import os
import runpy
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import find


class ProcessorTests(unittest.TestCase):
    def check_jobs(self):
        return runpy.run_path(str(Path(__file__).with_name("check.py")))["JOBS"]

    def test_worker_counts(self):
        for affinity, count, expected in (
            (None, 3, 3),
            (None, None, 1),
            (Mock(side_effect=OSError), 4, 4),
            (Mock(side_effect=NotImplementedError), 2, 2),
            (Mock(return_value={1, 3}), 16, 2),
            (Mock(return_value=set()), 16, 1),
        ):
            with (
                self.subTest(affinity=affinity, count=count),
                patch.dict(os.environ, JOBS=""),
                patch.object(os, "sched_getaffinity", affinity, create=True),
                patch.object(os, "cpu_count", return_value=count),
            ):
                self.assertEqual(self.check_jobs(), expected)
                self.assertEqual(find.processors(), expected)

    def test_explicit_jobs_does_not_query_affinity(self):
        with (
            patch.dict(os.environ, JOBS="6"),
            patch.object(
                os, "sched_getaffinity", side_effect=AssertionError, create=True
            ),
        ):
            self.assertEqual(self.check_jobs(), 6)

    def test_both_searches_cap_the_pool_without_affinity(self):
        from tempfile import TemporaryDirectory

        with (
            TemporaryDirectory() as folder,
            patch.dict(os.environ, XDG_CACHE_HOME=folder),
            patch.object(os, "sched_getaffinity", None, create=True),
            patch.object(os, "cpu_count", return_value=16),
            patch.object(find, "Pool") as pool,
            patch.multiple(
                find,
                ROOT=Path(folder),
                sources=list,
                table=lambda: ([],),
                roots=lambda: {"std": Path(folder)},
                gathered=lambda: None,
            ),
            patch("builtins.print"),
        ):
            find.stated([])
            find.all_simp_lemmas()
            self.assertEqual([args.args for args in pool.call_args_list], [(8,), (8,)])
