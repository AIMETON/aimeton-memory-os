import json
import sqlite3
import tempfile
import unittest
from pathlib import Path

from aimeton_memory_os.continuity import payload_digest
from aimeton_memory_os.live_shadow import _read_envelopes_ro, compile_envelope_bundle
from aimeton_memory_os.shadow_batch import advance


class Batch(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.source = Path(temp.name) / "e0"
        self.index = Path(temp.name) / "shadow"
        self.db = sqlite3.connect(self.source)
        self.addCleanup(self.db.close)
        self.db.execute("""CREATE TABLE evidence(evidence_id TEXT PRIMARY KEY, digest,
            partition_name, source_type, source_ref, source_object_id, observed_at, payload_json)""")
        self.add(1, "03")

    def add(self, n, day, bad=False):
        data = {"body": str(n)}
        with self.db:
            self.db.execute("INSERT INTO evidence VALUES(?,?,?,?,?,?,?,?)", (
                str(n), "bad" if bad else payload_digest(data), "p", "github.issue_comment",
                "https://api.github.com/repos/AIMETON/example/issues/comments/" + str(n),
                str(n), f"2027-01-{day}T00:00:00Z", json.dumps(data)))

    def step(self):
        return advance(self.source, self.index, recipe="v1", limit=2)

    def test_equivalent(self):
        self.step()
        self.add(2, "01")
        self.add(3, "02")
        self.add(4, "04")
        original = self.source.read_bytes()
        self.assertEqual([self.step()["compiled"] for _ in range(3)], [2, 1, 0])
        full = {e["evidence_id"]: compile_envelope_bundle(e)
                for e in _read_envelopes_ro(self.source)[0]}
        db = sqlite3.connect(self.index)
        self.addCleanup(db.close)
        self.assertEqual(full, {k: json.loads(b) for k, b in db.execute(
            "SELECT evidence_id,bundle FROM projections")})
        self.assertEqual(original, self.source.read_bytes())
        with self.assertRaises(ValueError):
            advance(self.source, self.index, recipe="v2")
        with self.db:
            self.db.execute("DELETE FROM evidence WHERE rowid=2")
        with self.assertRaises(ValueError):
            self.step()

    def test_rollback(self):
        self.step()
        self.add(2, "02")
        self.add(3, "01", True)
        with self.assertRaises(ValueError):
            self.step()
        db = sqlite3.connect(self.index)
        self.addCleanup(db.close)
        self.assertEqual(db.execute("SELECT cursor FROM generation").fetchone(), (1,))
        self.assertEqual(db.execute("SELECT count(*) FROM projections").fetchone(), (1,))
        with db:
            db.execute("UPDATE generation SET cursor=100")
        with self.assertRaises(ValueError):
            self.step()
        with self.assertRaises(ValueError):
            advance(self.source, self.source, recipe="v1")
