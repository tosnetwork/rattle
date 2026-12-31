# Copyright 2026 Anthropic PBC
# Copyright 2026 TOS Network
# SPDX-License-Identifier: Apache-2.0
# Modified by TOS Network in 2026.

"""Run with python3 -B -m unittest discover -s antt/mathlib/tools."""

import json
import os
import unittest
from contextlib import contextmanager
from multiprocessing import active_children, get_all_start_methods, get_context
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch


def index_once(path):
    import check

    # A repeated execution must fail even if the parent only gets one result.
    path.with_suffix(".seen").touch(exist_ok=False)
    return check.index(path)


def worker_names():
    import check

    return check.LIB, check.BASE


class CheckTests(unittest.TestCase):
    def test_selected_root_keeps_its_prop_copy(self):
        import check

        with TemporaryDirectory() as tmp, patch.object(check, "OVER", False):
            work = Path(tmp)
            (work / "out").mkdir()
            manifest = work / "out/asked.tsv"
            manifest.write_text("A\tA\ta\nA\tA@u\ta0\nB\tB\tb\n")
            run = SimpleNamespace(lean=["A", "B", "A"], name=["a", "b", "a0"])
            self.assertEqual(
                check.requested_labels(run, ["A"], work), {0: "A", 2: "A@u"}
            )
            with patch.object(check, "fail", side_effect=SystemExit(3)):
                with self.assertRaises(SystemExit):
                    check.requested_labels(run, ["C"], work)
                complete = manifest.read_text()
                manifest.write_text("A\tA\ta\n")
                with self.assertRaises(SystemExit):
                    check.requested_labels(run, ["A"], work)
                manifest.write_text(complete)
                run.lean[-1] = "B"
                with self.assertRaises(SystemExit):
                    check.requested_labels(run, ["A"], work)
                run.name.pop()
                with self.assertRaises(SystemExit):
                    check.requested_labels(run, ["A"], work)

    def test_statement_files_are_distinct(self):
        import check

        labels = ["axioms", "Axioms", "x/y", "x_y", "x" * 90, "x" * 91]
        names = check.file_names(labels)
        self.assertEqual(len({x.lower() for x in names}), len(labels))
        self.assertTrue(all("/" not in x for x in names))

    @patch.dict(os.environ, JOBS="1")
    def test_large_map(self):
        import check

        with check.ProcessPoolExecutor(2) as pool:
            self.assertEqual(
                list(check.map_batches(pool, abs, range(-20000, 1))),
                list(range(20000, -1, -1)),
            )
            with self.assertRaises(TypeError):
                list(check.map_batches(pool, abs, [None]))

    @patch.dict(os.environ, JOBS="1")
    def test_drafts_across_batches(self):
        import check

        with TemporaryDirectory() as folder:
            root = Path(folder)
            names = [f"Module{i}" for i in range(5386)]
            paths = [root / f"{name}.jsonl" for name in names]
            for name, path in zip(names, paths, strict=True):
                row = {
                    "kind": "text",
                    "name": name,
                    "lean": name,
                    "sig": name,
                    "uses": [],
                    "term_uses": [],
                }
                path.write_text(
                    json.dumps({"module": name}) + "\n" + json.dumps(row) + "\n",
                    encoding="utf-8",
                )
            previous = set(active_children())
            with check.ProcessPoolExecutor(2) as pool:
                submit = pool.map
                bursts = []

                def counted(function, batch, *, chunksize=1):
                    self.assertIs(function, check.index)
                    bursts.append(len(range(0, len(batch), chunksize)))
                    return submit(index_once, batch, chunksize=chunksize)

                run = check.Run(root, root, pool)
                with patch.object(pool, "map", counted):
                    run.load(paths)
                # Check the submission bound even when an unbounded map wins the race.
                self.assertLessEqual(max(bursts), 64)
                self.assertEqual(list(run.modules), names)
                self.assertEqual(run.name, names)
                self.assertEqual(run.out, {})
                self.assertEqual(len(list(root.glob("*.seen"))), len(names))
                workers = set(active_children()) - previous
                self.assertTrue(workers)
                # The error comes after the first batch was consumed.
                paths[-1].write_text("{", encoding="utf-8")
                with self.assertRaises(json.JSONDecodeError):
                    check.Run(root, root, pool).load(paths)
            for worker in workers:
                self.assertFalse(worker.is_alive())
                self.assertEqual(worker.exitcode, 0)

    @patch.dict(os.environ, JOBS="1")
    def test_over_with_fresh_workers(self):
        spawn = self.check_worker_imports("spawn")
        if "forkserver" not in get_all_start_methods():
            return
        self.assertEqual(self.check_worker_imports("forkserver"), spawn)

    def check_worker_imports(self, method):
        import check

        # A fresh interpreter imports check without the parent's --over flag.
        executor = check.ProcessPoolExecutor

        @contextmanager
        def pool(*args, **kwargs):
            with executor(*args, mp_context=get_context(method), **kwargs) as workers:
                names = workers.submit(worker_names).result(timeout=30)
                self.assertEqual(names, ("proof", "mathlib"))
                yield workers

        with TemporaryDirectory() as folder:
            top = Path(folder)
            (top / "src/Base").mkdir(parents=True)
            (top / "coded/src").mkdir(parents=True)
            for name in ("Lib", "Base/Choice", "Support"):
                (top / f"src/{name}.antt").touch()
            work = top / "work"
            drafts = work / "out/draft"
            drafts.mkdir(parents=True)

            def draft(module, name, uses):
                item = {
                    "kind": "text",
                    "name": name,
                    "sig": name,
                    "lean": name,
                    "uses": uses,
                    "term_uses": [],
                }
                (drafts / f"{module}.jsonl").write_text(
                    json.dumps({"module": module}) + "\n" + json.dumps(item) + "\n",
                    encoding="utf-8",
                )

            draft("A", "x", [])
            draft("B", "y", [["y", "proof.B"], ["x", "proof.A"]])
            draft("C", "held-type-z", [["z", "mathlib.Support"]])

            class ReachedAntt(Exception):
                pass

            # Stop at the first call to antt and inspect its inputs.
            with (
                patch.multiple(
                    check,
                    TOP=top,
                    OVER=True,
                    LIB="proof",
                    BASE="mathlib",
                    ProcessPoolExecutor=pool,
                ),
                patch.object(check.Run, "antt", side_effect=ReachedAntt),
                self.assertRaises(ReachedAntt),
            ):
                check.main(["--over", str(work), str(top), "y", "held-type-z"])

            src = work / "tree/src"
            self.assertEqual((src / "A.antt").read_text("utf-8").strip(), "x")
            self.assertEqual(
                (src / "B.antt").read_text("utf-8").strip(), "from proof.A use x\n\ny"
            )
            self.assertEqual(
                (src / "C.antt").read_text("utf-8").strip(),
                "from mathlib.Support use z\n\nheld-type-z",
            )
            imports = (work / "top/src/All.antt").read_text("utf-8")
            self.assertIn("from mathlib.Support use", imports)
            self.assertIn("from mathlib.Base.Choice use", imports)
            return imports, {p.name: p.read_bytes() for p in src.glob("*.antt")}
