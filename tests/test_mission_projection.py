import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from aimeton_memory_os.continuity import load_json, payload_digest, recover_mission_projection


class ProjectionTest(unittest.TestCase):
    def setUp(self):
        fixtures = ROOT / "tests" / "fixtures" / "continuity"
        self.state = load_json(fixtures / "mission_state.json")
        self.items = load_json(fixtures / "evidence.json")
        self.pin = self.digest()

    def digest(self):
        return payload_digest({"state": self.state, "evidence": self.items})

    def read(self, pin=None):
        return recover_mission_projection(self.state, self.items,
                                         authorized_scope=self.state["scope"],
                                         expected_digest=pin or self.pin)

    def test_detached_replay(self):
        view = self.read()
        self.assertEqual(json.loads(json.dumps(view)), self.read())
        self.assertEqual(view["commitments"], self.state["open"])
        self.assertEqual(view["permitted_mutations"], [])
        view["decisions"].clear()
        self.assertTrue(self.read()["decisions"])

    def test_rewritten_metadata(self):
        self.items[0]["source_ref"] = "elsewhere"
        with self.assertRaises(ValueError):
            self.read()

    def test_scope_revoked(self):
        with self.assertRaises(PermissionError):
            recover_mission_projection(self.state, self.items,
                                       authorized_scope="other", expected_digest=self.pin)

    def test_duplicate(self):
        self.items *= 2
        with self.assertRaises(ValueError):
            self.read(self.digest())

    def test_decision_without_evidence(self):
        self.state["decisions"][0]["evidence_ref"] = "absent"
        with self.assertRaises(ValueError):
            self.read(self.digest())

    def test_blocker(self):
        self.state["blockers"] = ["missing review"]
        self.assertIsNone(self.read(self.digest())["next_step_candidate"])

    def test_corrupted_payload_even_with_new_pin(self):
        self.items[0]["payload"] = {}
        with self.assertRaises(ValueError):
            self.read(self.digest())
