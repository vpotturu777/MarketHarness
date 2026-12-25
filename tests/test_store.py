from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from dataclasses import replace
from multiprocessing import get_context
import os
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from marketharness.store import inspect, run
from tests.test_core import CASE


def interrupted_run(path, commit_first):
    """Exit the child abruptly, leaving the caller without an acknowledgement."""
    class InterruptedConnection(sqlite3.Connection):
        def commit(self):
            if commit_first:
                super().commit()
            os._exit(71)

    connect = sqlite3.connect
    with patch("marketharness.store.sqlite3.connect",
               side_effect=lambda *a, **kw: connect(*a, factory=InterruptedConnection, **kw)):
        run(path, "first", CASE)


class StoreTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "runs.db"

    def test_inspection_does_not_create_database(self):
        with self.assertRaises(KeyError):
            inspect(self.path, "missing")
        self.assertFalse(self.path.exists())

    def test_same_key_returns_receipt_without_recomputation(self):
        result = run(self.path, "first", CASE)
        with patch("marketharness.store.decide", side_effect=AssertionError("recomputed")):
            self.assertEqual(run(self.path, "first", CASE), result)
            self.assertEqual(inspect(self.path, "first"), result)

    def test_key_collision_keeps_original(self):
        original = run(self.path, "first", CASE)
        with self.assertRaises(ValueError):
            run(self.path, "first", replace(CASE, ask_ticks=5000))
        self.assertEqual(inspect(self.path, "first"), original)

    def test_concurrent_submissions_have_one_effect(self):
        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(lambda _: run(self.path, "first", CASE), range(12)))
        self.assertEqual(results, [inspect(self.path, "first")] * 12)
        with closing(sqlite3.connect(self.path)) as db:
            total = db.execute("SELECT sum(units), sum(cash_delta_ticks) FROM fills").fetchone()
        self.assertEqual(total, (1, -5600))

    def test_no_position_on_abstention(self):
        result = run(self.path, "empty", replace(CASE, estimates=()))
        self.assertIsNone(result["fill"])

    def interrupt(self, commit_first):
        child = get_context("spawn").Process(target=interrupted_run, args=(self.path, commit_first))
        child.start()
        child.join(10)
        if child.is_alive():
            child.kill()
            child.join()
            self.fail("worker hung")
        self.assertEqual(child.exitcode, 71)

    def test_exit_before_commit(self):
        self.interrupt(False)
        with self.assertRaises(KeyError):
            inspect(self.path, "first")
        result = run(self.path, "first", CASE)
        self.assertEqual(result["fill"], {"units": 1, "cash_delta_ticks": -5600})

    def test_exit_after_commit(self):
        self.interrupt(True)
        saved = inspect(self.path, "first")
        self.assertEqual(saved["fill"], {"units": 1, "cash_delta_ticks": -5600})
        self.assertEqual(run(self.path, "first", CASE), saved)
