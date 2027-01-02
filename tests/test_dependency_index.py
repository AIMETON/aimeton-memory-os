import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

from aimeton_memory_os.dependency_index import update


class DependencyReplay(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / "shadow.db"

    def snapshot(self):
        with closing(sqlite3.connect(self.path)) as db:
            return {n: json.loads(r) for n, r in db.execute(
                "SELECT node,refs FROM heads WHERE scope='C02'")}

    def test_full_oracle_after_each_delivery(self):
        latest = {}
        events = [("board", 1, ["net", "test"]), ("net", 1, ["s4p"]),
                  ("other", 1, []), ("test", 1, ["s4p"]), ("s4p", 2, []),
                  ("s4p", 1, []), ("s4p", 2, []), ("net", 2, []), ("s4p", 3, [])]

        def full(n):
            rev, parents = latest.get(n, (None, []))
            result = {n: rev}
            for p in parents:
                result.update(full(p))
            return result

        for n, v, parents in events:
            if n not in latest or latest[n][0] < v:
                latest[n] = v, parents
            changed = update(self.path, "C02", n, v, parents)
            self.assertEqual(self.snapshot(), {k: full(k) for k in latest})
        self.assertEqual(set(changed), {"s4p", "test", "board"})
        update(self.path, "other", "s4p", 99, [])
        self.assertEqual(self.snapshot()["board"]["s4p"], 3)

    def test_atomic_abort(self):
        update(self.path, "C02", "b", 1, ["a"])
        before = self.snapshot()
        for args in [("a", 1, ["b"], 10), ("a", 1, [], 1), ("b", 1, [], 10)]:
            with self.assertRaises(ValueError):
                update(self.path, "C02", *args[:3], budget=args[3])
            self.assertEqual(before, self.snapshot())
        self.assertEqual(update(self.path, "C02", "a", 1, [])["b"]["a"], 1)
