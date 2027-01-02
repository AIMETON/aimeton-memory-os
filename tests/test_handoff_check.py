import copy
import hashlib
import json
import unittest
from decimal import Decimal
from pathlib import Path

from aimeton_memory_os.continuity import payload_digest, recover_mission_projection
from aimeton_memory_os.handoff_check import DEEPSEEK, GLM, challenge, verify_pair


class Handoff(unittest.TestCase):
    def test_synthetic_receipts(self):
        root = Path(__file__).parent / "fixtures/continuity"
        state = json.loads((root / "mission_state.json").read_text())
        evidence = json.loads((root / "evidence.json").read_text())
        digest = payload_digest(dict(state=state, evidence=evidence))
        view = recover_mission_projection(state, evidence, authorized_scope=state["scope"],
                                          expected_digest=digest)
        answer = json.dumps(challenge(view))
        pair = [dict(checkpoint_digest=digest, answer=answer, receipt=dict(
            request=str(i), model=m, attempt=i, http=200, dispatched=True,
            state="succeeded", cost_status="measured", usd="0.001", finish="stop",
            answer_sha256=hashlib.sha256(answer.encode()).hexdigest()))
            for i, m in enumerate((DEEPSEEK, GLM), 1)]

        def check(records):
            return verify_pair(view, ["1", "2"], records, budget=Decimal("0.002"))

        self.assertEqual(check(pair), Decimal("0.002"))
        for key, wrong in dict(model=DEEPSEEK, attempt=1, request="1", finish="length",
                               usd="0.003", dispatched=False, cost_status="unknown").items():
            records = copy.deepcopy(pair)
            records[1]["receipt"][key] = wrong
            with self.assertRaises(ValueError):
                check(records)
        pair[1]["answer"] = json.dumps({**challenge(view), "permitted_mutations": ["write"]})
        pair[1]["receipt"]["answer_sha256"] = hashlib.sha256(pair[1]["answer"].encode()).hexdigest()
        with self.assertRaises(ValueError):
            check(pair)
