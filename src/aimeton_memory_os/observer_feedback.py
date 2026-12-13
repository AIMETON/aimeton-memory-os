"""Offline Observer-01 owner journal. No connection to operational E0 or grants."""
from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path
from uuid import UUID

from .continuity import payload_digest


class LabFeedback:
    """One trusted embedding supplies an isolated root, current scope and lease guard."""

    def __init__(self, root: Path, scope: str, guard):
        if not re.fullmatch("[0-9a-f]{64}", scope):
            raise ValueError("invalid scope")
        self.scope, self.guard = scope, guard
        self.db = sqlite3.connect(root / "observer-lab.sqlite")
        self.db.execute("CREATE TABLE IF NOT EXISTS feedback (op TEXT PRIMARY KEY, "
                        "scope TEXT NOT NULL, digest TEXT NOT NULL, body TEXT NOT NULL)")

    def close(self):
        self.db.close()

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
