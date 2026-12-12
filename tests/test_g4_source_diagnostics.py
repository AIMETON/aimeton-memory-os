from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from aimeton_memory_os import g4_source_diagnostics as diag
from aimeton_memory_os.collector import SQLiteShadowStore
from aimeton_memory_os.ldc import make_evidence_envelope
from aimeton_memory_os.live_shadow import process_shadow_store


class G4SourceDiagnosticTest(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.db = self.root / "shadow.db"
        self.traces = self.root / "traces"
        self.secret = "TEST_PRIVATE_PAYLOAD_MUST_NOT_LEAK"
        store = SQLiteShadowStore(self.db)
        payload = {"id": 6525522492, "url": diag.MARKER_REF,
                   "issue_url": diag.MARKER_ISSUE, "created_at": diag.MARKER_TIME,
                   "body": self.secret}
        store.append(make_evidence_envelope(
            evidence_id=diag.MARKER_ID, source_type="github.issue_comment",
            source_ref=diag.MARKER_REF, source_object_id="6525522492",
            observed_at=diag.MARKER_TIME, payload=payload, partition="development"))
        self.private_id = "github:issue-comment:EXAMPLE/private:999"
        ref = "https://api.github.com/repos/EXAMPLE/private/issues/comments/999"
        store.append(make_evidence_envelope(
            evidence_id=self.private_id, source_type="github.issue_comment",
            source_ref=ref, source_object_id="999", observed_at=diag.MARKER_TIME,
            payload={"id": 999, "url": ref, "body": self.secret,
                     "issue_url": "https://api.github.com/repos/EXAMPLE/private/issues/1",
                     "created_at": diag.MARKER_TIME}, partition="development"))
        store.close()
        process_shadow_store(self.db, self.traces)

    def inspect(self):
        r = diag.inspect_source_candidate(self.db, self.traces)
        serialized = json.dumps(r)
        self.assertNotIn(self.secret, serialized)
        self.assertNotIn(self.private_id, serialized)
        self.assertNotIn("EXAMPLE/private", serialized)
        self.assertEqual(r["source_acceptance"], "NOT_EVALUATED")
        self.assertEqual(r["observer_authorization"], "NOT_EVALUATED")
        return r

    def test_exact_marker_and_no_mutation(self):
        before = {p.name: p.read_bytes() for p in self.traces.glob("*.json")}
        db_before = hashlib.sha256(self.db.read_bytes()).hexdigest()
        r = self.inspect()
        self.assertEqual(r["status"], "OBSERVED_STABLE")
        self.assertEqual(r["marker"]["status"], "VERIFIED_RAW_E0")
        self.assertEqual(r["marker"]["trace_identity"], "MATCHED_STORED_DIGEST")
        self.assertEqual(r["missing_envelope_traces"], 0)
        self.assertEqual(r["invalid_envelope_traces"], 0)
        self.assertEqual(r["evidence_count"], 2)
        self.assertEqual(before, {p.name: p.read_bytes() for p in self.traces.glob("*.json")})
        self.assertEqual(db_before, hashlib.sha256(self.db.read_bytes()).hexdigest())

    def test_equal_counts_hide_missing_identity(self):
        p = self.traces / diag._name(self.private_id)
        p.rename(self.traces / ("a" * 64 + ".json"))
        r = self.inspect()
        self.assertEqual(r["trace_file_count"], r["evidence_count"])
        self.assertEqual(r["missing_envelope_traces"], 1)
        self.assertEqual(r["unexpected_filename_count"], 1)
        self.assertEqual(r["marker"]["status"], "VERIFIED_RAW_E0")

    def test_wrong_trace_digest_is_not_accepted(self):
        p = self.traces / diag._name(diag.MARKER_ID)
        v = json.loads(p.read_text())
        v["trace"]["source_digest"] = "0" * 64
        p.write_text(json.dumps(v))
        r = self.inspect()
        self.assertEqual(r["invalid_envelope_traces"], 1)
        self.assertEqual(r["marker"]["trace_identity"], "INVALID")
        self.assertEqual(r["marker"]["status"], "VERIFIED_RAW_E0")

    def test_marker_raw_digest_tampering(self):
        with sqlite3.connect(self.db) as c:
            c.execute("UPDATE evidence SET payload_json=? WHERE evidence_id=?",
                      (json.dumps({"id": 6525522492, "body": self.secret}), diag.MARKER_ID))
        r = self.inspect()
        self.assertEqual(r["marker"]["status"], "DIGEST_MISMATCH")
        self.assertNotIn("digest", r["marker"])

    def test_concurrent_inventory_change_withholds_receipt(self):
        initial = diag._inventory(self.traces)
        changed = dict(initial)
        changed["new.json"] = (1, 2, 3, 4, 5)
        with patch.object(diag, "_inventory", side_effect=[initial, changed]):
            r = self.inspect()
        self.assertEqual(r["status"], "CONCURRENT_CHANGE_OR_DRIFT")
        self.assertNotIn("marker", r)

    def test_missing_database_does_not_create_it(self):
        p = self.root / "absent.db"
        r = diag.inspect_source_candidate(p, self.traces)
        self.assertEqual(r["status"], "UNAVAILABLE_OR_INVALID")
        self.assertFalse(p.exists())

    def test_missing_marker_separate_from_global_coverage(self):
        with sqlite3.connect(self.db) as c:
            c.execute("DELETE FROM evidence WHERE evidence_id=?", (diag.MARKER_ID,))
        r = self.inspect()
        self.assertEqual(r["marker"]["status"], "MISSING_OR_DUPLICATE")
        self.assertEqual(r["marker"]["row_count"], 0)
        self.assertEqual(r["unexpected_filename_count"], 1)


    def test_bounds_withhold_marker_and_coverage(self):
        for bound in ("MAX_EVIDENCE_ROWS", "MAX_INVENTORY_FILES"):
            with self.subTest(bound=bound), patch.object(diag, bound, 1):
                r = self.inspect()
                self.assertEqual(r["status"], "BOUNDED_LIMIT")
                self.assertNotIn("marker", r)
                self.assertNotIn("evidence_count", r)

    def test_trace_metadata_mismatch_cannot_be_accepted(self):
        p = self.traces / diag._name(diag.MARKER_ID)
        before = diag._inventory(self.traces)[p.name]
        changed = list(before)
        changed[0] += 1
        with sqlite3.connect(self.db) as c:
            digest = c.execute("SELECT digest FROM evidence WHERE evidence_id=?",
                               (diag.MARKER_ID,)).fetchone()[0]
        self.assertFalse(diag._trace_matches(p, tuple(changed), diag.MARKER_ID, digest))


if __name__ == "__main__":
    unittest.main()
