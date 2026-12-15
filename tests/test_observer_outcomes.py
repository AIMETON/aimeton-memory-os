import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from aimeton_memory_os.observer_feedback import DecisionFeedback, payload_digest


class OutcomeTests(unittest.TestCase):
    def test_owner(self):
        scope = "a"*64
        path = tempfile.TemporaryDirectory()
        self.addCleanup(path.cleanup)
        root = Path(path.name)
        port = DecisionFeedback(root, scope, bool)
        legacy = "observer-minimax-w4-v1"
        prior = None
        for i in range(3):
            event = (payload_digest(["AIMETON/aimeton-infrastructure",49129176441,
                                     151127960508,legacy]) if not i else str(i)*64)
            key = payload_digest(["observer-decision-v1",scope,event])
            result = dict(scope=scope, operation=key, event=event, index=i, prior=prior,
                          request="obs-"+key if i else legacy, model=port.models[i],
                          attempt=11+i, usd="0.000000099", answer_sha256="b"*64 if i else None,
                          decision=(None,None,"REVIEW")[i],
                          reason=("exact_ok_mismatch","invalid_label","verified")[i])
            for change in (dict(raw="text"),dict(reason="goal"),dict(attempt=11 if i else 1),
                           dict(prior="f"*64),dict(usd="1"),dict(model="other")):
                with self.assertRaises(ValueError):
                    port.record(key, result | change)
            if i:
                with self.assertRaises(ValueError):
                    port.record(key, result | dict(model=port.models[i-1]))
            prior = port.record(key,result)
            port.close()
            port = DecisionFeedback(root,scope,bool)
            self.assertEqual(port.lookup(key), {"result":result,"digest":prior})
            self.assertEqual(port.record(key,result), prior)
            if i:
                with self.assertRaises(sqlite3.IntegrityError):
                    alt = payload_digest(["observer-decision-v1",scope,"d"*64])
                    port.record(alt,dict(result,event="d"*64,operation=alt,request="obs-"+alt))
        port.db.execute("UPDATE feedback SET digest='tampered' WHERE op=?", (key,))
        with self.assertRaises(ValueError):
            port.lookup(key)
        port.close()


class PublicOutcomeTests(unittest.TestCase):
    def setUp(self):
        path = tempfile.TemporaryDirectory()
        self.addCleanup(path.cleanup)
        self.root = Path(path.name)
        self.scope = "a" * 64
        self.open_port()

    def open_port(self):
        self.port = DecisionFeedback(self.root, self.scope, bool)
        self.addCleanup(self.port.close)

    def outcome(self, idx=1, prior=None, deepseek=True, glm=True):
        source = dict(url="https://api.proxy.gonka.gg/v1/models", observed_at=100.25 + idx,
                      deepseek=deepseek, glm=glm)
        event = payload_digest(["observer-public-catalogue-v1", deepseek, glm])
        key = payload_digest(["observer-decision-v1", self.scope, event])
        wait = deepseek and glm
        return dict(scope=self.scope, operation=key, event=event, index=idx, prior=prior,
                    request="obs-" + key, model=self.port.models[1 if deepseek else 2],
                    attempt=13 + idx, usd="0.000000099", answer_sha256="b" * 64,
                    decision="WAIT" if wait else "REVIEW", reason="verified", source=source,
                    next_action="wait_catalogue_change" if wait else "review_routes")

    def record(self, value):
        return self.port.record(value["operation"], value)

    def test_public_chain_replay_and_tamper(self):
        first = self.outcome()
        previous = self.record(first)
        self.assertEqual(self.record(first), previous)
        self.port.close()
        self.open_port()
        self.assertEqual(self.port.lookup(first["operation"])["digest"], previous)
        second = self.outcome(2, previous, deepseek=False)
        for change in (dict(prior="1" * 64), dict(model=self.port.models[1]),
                       dict(attempt=14), dict(source=dict(second["source"], observed_at=101.25))):
            with self.assertRaises(ValueError):
                self.record(second | change)
        latest = self.record(second)
        with self.assertRaises(ValueError):
            self.record(self.outcome(3, latest))
        third = self.outcome(3, latest, glm=False)
        self.record(third)
        self.port.db.execute("UPDATE feedback SET digest='bad' WHERE op=?", (first["operation"],))
        with self.assertRaises(ValueError):
            self.port.lookup(third["operation"])

    def test_only_verified_wait_can_wait(self):
        first = self.outcome()
        for change in (dict(attempt=13), dict(next_action="review_routes"), dict(prior="0" * 64),
                       dict(decision="REVIEW"), dict(reason="truncated"),
                       dict(model=self.port.models[0]), dict(raw="untrusted")):
            with self.assertRaises(ValueError):
                self.record(first | change)
        for change in (dict(url="other"), dict(glm=1), dict(extra="text"), dict(deepseek=False),
                       dict(observed_at=-1.0), dict(observed_at=42)):
            with self.assertRaises(ValueError):
                self.record(dict(first, source=first["source"] | change))
        previous = self.record(dict(first, reason="truncated", next_action="review_routes"))
        with self.assertRaises(ValueError):
            self.record(self.outcome(2, previous, glm=False))
        self.record(self.outcome(2, previous, deepseek=False))
