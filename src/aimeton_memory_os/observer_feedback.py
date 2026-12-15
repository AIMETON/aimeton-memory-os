"""Observer-01 owner journals. Separate from E0. The host supplies the live guard."""
from __future__ import annotations

import json
import math
import re
import sqlite3
from pathlib import Path
from uuid import UUID

from .continuity import payload_digest


class _Journal:
    """One trusted embedding supplies an isolated root, current scope and lease guard."""

    filename: str

    def __init__(self, root: Path, scope: str, guard):
        if not re.fullmatch("[0-9a-f]{64}", scope):
            raise ValueError("invalid scope")
        self.scope, self.guard = scope, guard
        self.db = sqlite3.connect(root / self.filename)
        self.db.execute("CREATE TABLE IF NOT EXISTS feedback (op TEXT PRIMARY KEY, "
                        "scope TEXT NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL)")

    def close(self):
        self.db.close()

    def lookup(self, key):
        self.guard()
        row = self.db.execute("SELECT digest,body FROM feedback WHERE scope=? AND op=?",
                              (self.scope, key)).fetchone()
        if row is None:
            return None
        value = json.loads(row[1])
        self._check(key, value)
        if payload_digest(value) != row[0]:
            raise ValueError("stored digest mismatch")
        return {"result": value, "digest": row[0]}

    def record(self, key, result):
        body = json.dumps(result, sort_keys=True, allow_nan=False)
        if len(body.encode()) > 16384:
            raise ValueError("excessive feedback")
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self.guard()
            self._check(key, result)
            h = payload_digest(result)
            existing = self.db.execute("SELECT digest,body FROM feedback WHERE op=?", (key,)).fetchone()
            if existing is None:
                self.db.execute("INSERT INTO feedback VALUES (?,?,?,?)", (key,self.scope,h,body))
            elif existing != (h,body):
                raise ValueError("conflicting feedback")
            self.guard()
        return h


class LabFeedback(_Journal):
    filename = "observer-lab.sqlite"

    def _check(self, key, value):
        if value["scope"] != self.scope or key != value["operation"]:
            raise PermissionError("foreign operation")
        if payload_digest(["observer-feedback-v1", self.scope, str(UUID(value["event"]))]) != key:
            raise ValueError("operation binding")
        if set(value) != {"scope", "operation", "event", "version", "facts", "unknown", "prior",
                          "context", "snapshot", "source", "artifact", "mission_version", "checkpoint"}:
            raise ValueError("unsupported schema")
        facts = value["facts"]
        if (not isinstance(facts, dict) or not facts or not set(facts) <= {"K1","K2"}
                or value["unknown"] != sorted({"K1","K2"} - facts.keys())
                or not all(isinstance(v, str) and v for v in facts.values())):
            raise ValueError("invalid coverage")
        if len(facts) == 2:
            row = self.db.execute("SELECT body FROM feedback WHERE scope=? AND digest=?",
                                  (self.scope, value["prior"])).fetchone()
            if not row:
                raise ValueError("missing predecessor")
            prior = json.loads(row[0])
            if (payload_digest(prior) != value["prior"] or prior["version"] != value["version"]
                    or prior["facts"] != {"K1": facts["K1"]} or facts["K1"] == facts["K2"]):
                raise ValueError("invalid predecessor")
        elif value["prior"] is not None:
            raise ValueError("unnecessary predecessor")


class DecisionFeedback(_Journal):
    """Fixed-scope, measured outcomes only. No raw content or mission truth."""
    filename = "observer-decisions.sqlite"
    models = ("MiniMaxAI/MiniMax-M2.7", "deepseek-ai/DeepSeek-V4-Flash-0731",
              "zai-org/GLM-5.3-Flash")

    def __init__(self, root, scope, guard):
        guard()
        super().__init__(root, scope, guard)
        with self.db:
            for field in ("index", "attempt"):
                self.db.execute(f"""CREATE UNIQUE INDEX IF NOT EXISTS unique_{field}
                    ON feedback(scope, json_extract(body, '$.{field}'))""")

    def _catalogue(self, value):
        source = value["source"]
        if (type(source) is not dict or set(source) != {"url", "observed_at", "deepseek", "glm"}
                or source["url"] != "https://api.proxy.gonka.gg/v1/models"
                or type(source["observed_at"]) is not float or not math.isfinite(source["observed_at"])
                or source["observed_at"] <= 0
                or type(source["deepseek"]) is not bool or type(source["glm"]) is not bool):
            raise ValueError("invalid catalogue projection")
        deepseek, glm = source["deepseek"], source["glm"]
        if (value["event"] != payload_digest(["observer-public-catalogue-v1", deepseek, glm])
                or value["attempt"] <= 13 or not 1 <= value["index"] <= 3
                or not ((value["model"] == self.models[1] and deepseek)
                        or (value["model"] == self.models[2] and glm))):
            raise ValueError("unbound catalogue outcome")
        wait = value["decision"] == "WAIT" and value["reason"] == "verified"
        if value["next_action"] != ("wait_catalogue_change" if wait else "review_routes"):
            raise ValueError("inconsistent next action")
        return "WAIT" if deepseek and glm else "REVIEW"

    def _check(self, key, value):
        from decimal import Decimal
        fields = {"scope", "operation", "event", "prior", "index", "request",
                  "model", "attempt", "usd", "answer_sha256", "decision", "reason"}
        public = "source" in value
        if public:
            fields.update(("source", "next_action"))
        if set(value) != fields:
            raise ValueError("unsupported schema")
        if value["scope"] != self.scope or key != value["operation"]:
            raise PermissionError("foreign operation")
        event = value["event"]
        idx = value["index"]
        if (type(idx) is not int or not 0 <= idx <= (3 if public else 2) or not re.fullmatch("[0-9a-f]{64}", event)
                or key != payload_digest(["observer-decision-v1", self.scope, event])
                or type(value["attempt"]) is not int or value["model"] not in self.models):
            raise ValueError("operation binding")
        if self.db.execute("""SELECT 1 FROM feedback WHERE scope=?
                               AND (json_type(body, '$.source') IS NOT NULL) != ? LIMIT 1""",
                           (self.scope, public)).fetchone():
            raise ValueError("mixed decision histories")
        if public:
            expected = self._catalogue(value)
        elif idx == 0:
            legacy = "observer-minimax-w4-v1"
            if (event != payload_digest(["AIMETON/aimeton-infrastructure", 49129176441,
                                        151127960508, legacy])
                    or value["request"] != legacy or value["attempt"] != 11
                    or value["model"] != self.models[0] or value["usd"] != "0.000000099"
                    or value["prior"] is not None or value["answer_sha256"] is not None
                    or value["decision"] is not None or value["reason"] != "exact_ok_mismatch"):
                raise ValueError("invalid historical evidence")
            return
        else:
            expected = ("WAIT", "REVIEW")[idx - 1]
        label = value["decision"]
        reason = "invalid_label" if label is None else (
            "verified" if label == expected else "wrong_label")
        if (label not in (None, "WAIT", "REVIEW") or value["reason"] not in (reason, "truncated")
                or not re.fullmatch("[0-9a-f]{64}", value["answer_sha256"])
                or value["request"] != "obs-" + key
                or not re.fullmatch(r"[0-9.]{1,28}([Ee][+-]?[0-9]{1,3})?", value["usd"])
                or not 0 <= Decimal(value["usd"]) <= Decimal("0.001")):
            raise ValueError("invalid outcome")
        if public and idx == 1:
            if value["prior"] is not None:
                raise ValueError("unexpected predecessor")
            return
        row = self.db.execute("""SELECT op,body FROM feedback WHERE scope=? AND digest=?
                              AND json_extract(body, '$.index')=?""",
                              (self.scope, value["prior"], idx - 1)).fetchone()
        if not row:
            raise ValueError("missing predecessor")
        prior = json.loads(row[1])
        self._check(row[0], prior)
        if public and (prior["source"]["observed_at"] >= value["source"]["observed_at"]
                       or prior["event"] == event):
            raise ValueError("stale or duplicate observation")
        if (payload_digest(prior) != value["prior"] or prior["attempt"] >= value["attempt"]
                or (prior["reason"] != "verified" and prior["model"] == value["model"])):
            raise ValueError("invalid predecessor")
