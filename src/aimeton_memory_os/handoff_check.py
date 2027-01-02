"""Offline comparison of two trusted controller exports. No live dispatch."""
import hashlib
import json
from decimal import Decimal

DEEPSEEK = "deepseek-ai/DeepSeek-V4-Flash-0731"
GLM = "zai-org/GLM-5.3-Flash"


def challenge(view):
    """Select only synthetic mission fields approved for this experiment."""
    if view["schema_version"] != "amos.mission-projection.v1" or view["permitted_mutations"] != []:
        raise ValueError("expected read-only mission")
    return {key: view[key] for key in (
        "objective", "decisions", "commitments", "constraints", "completed",
        "blockers", "evidence_refs", "next_step_candidate", "permitted_mutations"
    )}


def verify_pair(view, expected_requests, exports, *, budget):
    """Caller independently authenticates ledger rows and binds IDs to fresh sessions."""
    if not isinstance(budget, Decimal) or not budget.is_finite() or budget < 0:
        raise ValueError("invalid budget")
    if len(exports) != 2 or len(expected_requests) != 2:
        raise ValueError("two independent requests required")
    if not all(isinstance(x, str) and x.strip() for x in expected_requests):
        raise ValueError("missing request")
    if len(set(expected_requests)) != 2:
        raise ValueError("repeated request")
    expected = json.dumps(challenge(view), sort_keys=True, allow_nan=False)
    total = Decimal(0)
    attempts = set()
    for model, request, export in zip((DEEPSEEK, GLM), expected_requests, exports, strict=True):
        row, answer = export["receipt"], export["answer"]
        if (row["model"] != model or row["request"] != request
                or row["http"] != 200 or row["dispatched"] is not True
                or row["state"] != "succeeded" or row["cost_status"] != "measured"
                or row["finish"] != "stop" or type(row["attempt"]) is not int
                or row["attempt"] <= 0 or row["attempt"] in attempts
                or export["checkpoint_digest"] != view["checkpoint_digest"]
                or hashlib.sha256(answer.encode()).hexdigest() != row["answer_sha256"]):
            raise ValueError("inconsistent receipt")
        attempts.add(row["attempt"])
        cost = Decimal(row["usd"])
        if not cost.is_finite() or cost < 0 or total + cost > budget:
            raise ValueError("cost outside budget")
        total += cost
        if json.dumps(json.loads(answer), sort_keys=True, allow_nan=False) != expected:
            raise ValueError("mission drift")
    return total
