import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"src"))

from aimeton_memory_os.observer_feedback import LabFeedback, payload_digest


class FeedbackTests(unittest.TestCase):
    def test_reopen_conflict_scope_and_fence(self):
        with tempfile.TemporaryDirectory() as root:
            scope = "a"*64
            event = str(uuid4())
            key = payload_digest(["observer-feedback-v1",scope,event])
            result = dict(scope=scope, operation=key, event=event, version="V",
                          facts={"K1":"p1"}, unknown=["K2"], prior=None, context="h",
                          snapshot="s", source="r", artifact="a", mission_version=1, checkpoint="c")
            calls = []
            def guard():
                calls.append(1)
                if len(calls) == 2:
                    raise PermissionError("expired")
            port = LabFeedback(Path(root),scope,guard)
            with self.assertRaises(PermissionError):
                port.record(key,result)
            self.assertIsNone(port.lookup(key))
            h = port.record(key,result)
            port.close()
            port = LabFeedback(Path(root),scope,lambda: None)
            self.assertEqual(port.record(key,result),h)
            self.assertEqual(port.lookup(key)["result"],result)
            with self.assertRaises(ValueError):
                port.record(key,dict(result,artifact="different"))
            with self.assertRaises(PermissionError):
                port.record(key,dict(result,scope="b"*64))
            port.close()
