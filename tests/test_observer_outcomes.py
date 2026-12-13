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
