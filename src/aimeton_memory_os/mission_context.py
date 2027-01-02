"""Read-only, evidence-grounded engineering mission context over AMOS E0.

Local operator interface, not a public HTTP endpoint or a grant of authority.
Raw GitHub text remains untrusted; it never becomes an accepted E3 decision.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import time
from datetime import datetime, timezone
import json
import re
import sqlite3
from pathlib import Path
from typing import Any

_REPO = re.compile(r"^https://api\.github\.com/repos/([^/]+/[^/]+)/")
_SECRET = re.compile(
    r"(?i)(gh[pousr]_[a-z0-9_]{20,}|github_pat_[a-z0-9_]{20,}|"
    r"(?:password|secret|token|api[_-]?key)\s*[:=]\s*[^\s,;]{4,}|"
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----)"
)
_MAX_LIMIT = 500
_TEXT_LIMIT = 12000


def _sanitize(value: object) -> str:
    """Defensive output redaction; not a substitute for source ACLs."""
    text = str(value or "")
    return _SECRET.sub("[REDACTED]", text[:_TEXT_LIMIT])


def _repository(source_ref: str) -> str | None:
    match = _REPO.match(source_ref)
    return match.group(1) if match else None


def _subject(payload: dict[str, Any], source_type: str) -> str:
    if source_type == "github.pull_snapshot":
        return "PR #" + str(payload.get("number", "?"))
    issue = payload.get("issue")
    if isinstance(issue, dict) and issue.get("number") is not None:
        return "Issue #" + str(issue["number"])
    if payload.get("issue_url"):
        return "Issue #" + str(payload["issue_url"]).rstrip("/").rsplit("/", 1)[-1]
    if payload.get("number") is not None:
        return "Item #" + str(payload["number"])
    return _sanitize(payload.get("name") or source_type)


def _description(payload: dict[str, Any], source_type: str) -> str:
    issue = payload.get("issue")
    if source_type == "github.issue_comment":
        return _sanitize(payload.get("body"))
    if isinstance(issue, dict):
        return _sanitize(issue.get("title") or payload.get("event") or "")
    return _sanitize(payload.get("title") or payload.get("name") or payload.get("event") or "")


def _state(payload: dict[str, Any], source_type: str) -> str:
    if source_type == "github.workflow_run":
        return str(payload.get("conclusion") or payload.get("status") or "unknown")
    return str(payload.get("event") or payload.get("state") or "observed")


_PROCESS_KEY = secrets.token_bytes(32)


def _utc(value: str) -> datetime:
    instant = datetime.fromisoformat(value)
    if instant.tzinfo is None:
        raise ValueError("timezone required")
    return instant.astimezone(timezone.utc)


def _order(entry):
    return (_utc(entry["observed_at"]), entry["source_object_id"], entry["evidence_id"])


def _sign(data, key):
    raw = json.dumps(data, separators=(",", ":")).encode()
    return base64.urlsafe_b64encode(hmac.digest(key, raw, "sha256") + raw).decode()


def _resume(token, key, scope):
    if not isinstance(token, str) or len(token) > 16384:
        raise ValueError("invalid cursor")
    raw = base64.b64decode(token, altchars=b"-_", validate=True)
    if not hmac.compare_digest(hmac.digest(key, raw[32:], "sha256"), raw[:32]):
        raise ValueError("invalid cursor")
    data = json.loads(raw[32:])
    if data["scope"] != scope or data["expires"] <= time.time():
        raise ValueError("cursor expired or scope changed")
    return data


def compile_mission_context(
    db_path: str | Path,
    *,
    project: str,
    authorized_repositories: list[str],
    limit: int = 100,
    offset: int = 0,
    as_of: str | None = None,
    cursor: str | None = None,
    cursor_key: bytes = _PROCESS_KEY,
    subject: str = "local",
    policy_version: str = "development-v1",
) -> dict[str, Any]:
    """Build a bounded, reproducible mission view from a SQLite read transaction.

    Authorization MUST be established by the embedding controller before this
    call; the allowlist is trusted input, not an end-user-supplied bearer claim.
    Projects are exact repository IDs, no substring matching. Output has no
    action execution authority. Unverified prose remains SOURCE_ASSERTION.
    """
    if not isinstance(project, str) or not project or project not in authorized_repositories:
        raise PermissionError("project not in authenticated operator repository scope")
    if not isinstance(limit, int) or isinstance(limit, bool) or not 1 <= limit <= _MAX_LIMIT:
        raise ValueError("limit must be 1..500")
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        raise ValueError("offset must be non-negative")
    if as_of is not None and (not isinstance(as_of, str) or not as_of):
        raise ValueError("as_of must be a non-empty timestamp")

    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    cutoff = _utc(as_of) if as_of else None
    if not isinstance(cursor_key, bytes) or len(cursor_key) < 32:
        raise ValueError("cursor key requires at least 32 bytes")
    if cursor is not None and offset:
        raise ValueError("cannot combine cursor and offset")
    scope = [uri, project, sorted(authorized_repositories), subject, policy_version,
             cutoff.isoformat() if cutoff else None, limit]
    scope = hashlib.sha256(json.dumps(scope).encode()).hexdigest()
    resume = _resume(cursor, cursor_key, scope) if cursor is not None else None
    conn = sqlite3.connect(uri, uri=True)
    try:
        # One consistent SQLite snapshot; NO writes to E0.
        conn.execute("BEGIN")
        # E0 is append-only. Check the visible fingerprint again on resume.
        watermark = resume["watermark"] if resume else conn.execute(
            "SELECT coalesce(max(rowid),0) FROM evidence WHERE partition_name='development' "
            "AND instr(source_ref, ?) = 1", (f"https://api.github.com/repos/{project}/",)
        ).fetchone()[0]
        rows = conn.execute(
            """SELECT evidence_id,digest,partition_name,source_type,source_ref,
                      source_object_id,observed_at,payload_json
               FROM evidence WHERE partition_name='development' AND rowid <= ?
               AND instr(source_ref, ?) = 1""",
            (watermark, f"https://api.github.com/repos/{project}/"),
        )
        entries: list[dict[str, Any]] = []
        for eid, digest, partition, typ, ref, oid, observed, raw in rows:
            if _repository(str(ref)) != project or (cutoff is not None and _utc(observed) > cutoff):
                continue
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("invalid E0 payload object")
            entry = {
                "evidence_id": eid, "stored_digest": digest,
                "partition": partition, "source_type": typ,
                "source_ref": ref, "source_object_id": oid,
                "observed_at": observed, "subject": _subject(payload, typ),
                "description": _description(payload, typ),
                "state": _state(payload, typ),
                "claim_status": "SOURCE_ASSERTION" if typ == "github.issue_comment" else "SOURCE_OBSERVATION",
            }
            if typ == "github.source_representation_variant":
                entry["claim_status"] = "REPRESENTATION_ONLY_NOT_EVENT_AUTHORITY"
                entry["representation"] = {
                    "classification": payload.get("classification"),
                    "original_evidence_id": payload.get("original_evidence_id"),
                    "original_digest": payload.get("original_digest"),
                    "representation_digest": payload.get("representation_digest"),
                    "source_reported_at": payload.get("source_reported_at"),
                    "acquisition_clock": payload.get("acquisition_clock"),
                }
            entries.append(entry)
        entries.sort(key=_order)
        conn.commit()
    finally:
        conn.close()

    # Reconstruct current observed state by object, while preserving full history.
    latest: dict[tuple[str, str, str], dict[str, Any]] = {}
    for entry in entries:
        typ, oid = str(entry["source_type"]), str(entry["source_object_id"])
        if typ in {"github.pull_snapshot", "github.workflow_run"}:
            numeric, sep, version = oid.partition("@")
            if sep and numeric.isdecimal() and version == entry["observed_at"]:
                oid = numeric
        key = (entry["partition"], typ, oid)
        latest[key] = entry
    recent = sorted(latest.values(), key=_order, reverse=True)
    open_items = [e for e in recent if e["source_type"] == "github.pull_snapshot"
                  and e["state"] == "open"]
    failures = [e for e in recent if e["source_type"] == "github.workflow_run"
                and e["state"] in {"failure", "cancelled", "timed_out"}]
    comments = [e for e in recent if e["source_type"] == "github.issue_comment"]
    evidence_fingerprint = hashlib.sha256(
        json.dumps([(x["evidence_id"], x["stored_digest"]) for x in entries],
                   ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ).hexdigest()
    if resume:
        if resume["snapshot"] != evidence_fingerprint:
            raise ValueError("snapshot changed, restart pagination")
        after = (_utc(resume["after"][0]), *resume["after"][1:])
        offset = next((i for i, e in enumerate(entries) if _order(e) > after), len(entries))
    page = entries[offset:offset + limit]
    next_cursor = None
    if offset + limit < len(entries):
        last = page[-1]
        next_cursor = _sign({
            "scope": scope, "watermark": watermark, "snapshot": evidence_fingerprint,
            "expires": resume["expires"] if resume else int(time.time()) + 900,
            "after": [last["observed_at"], last["source_object_id"], last["evidence_id"]],
        }, cursor_key)
    return {
        "schema_version": "amos.mission-context.v1",
        "project": project, "mode": "SHADOW_READ_ONLY",
        "snapshot_id": "amos:mission:e0-index:" + evidence_fingerprint,
        "snapshot_note": "Index hash over stored E0 digests; independent raw-payload verification is not asserted",
        "as_of": as_of or (entries[-1]["observed_at"] if entries else None),
        "objective": {"status": "UNRESOLVED", "reason": "E0 activity alone does not prove a canonical mission goal"},
        "history": page, "history_total": len(entries),
        "pagination": {"next_cursor": next_cursor, "offset": offset, "limit": limit,
                       "next_offset": offset + limit if offset + limit < len(entries) else None},
        "decisions": {"status": "UNRESOLVED", "reason": "Source comments cannot automatically become authorized E3 decisions",
                      "source_assertions": comments[:20]},
        "current_experiments": {"status": "OBSERVED_CANDIDATES", "open_pull_requests": open_items[:30]},
        "contradictions": {"status": "NOT_EVALUATED",
                           "reason": "Conflicting source claims require E3/E4 and policy-aware verification",
                           "unresolved_source_representations": sum(
                               e.get("representation", {}).get("classification") == "unresolved"
                               for e in entries)},
        "constraints": ["read_only", "no_source_mutation", "no_implicit_E3_E4_promotion",
                        "no_autonomous_action_from_source_text"],
        "blockers": {"observed_failed_runs": failures[:30], "status": "SOURCE_OBSERVATIONS_ONLY"},
        "next_safe_step": {
            "kind": "PROPOSAL_NOT_COMMAND",
            "description": ("Review the newest failed workflow with its exact evidence reference"
                            if failures else "Verify mission objective and decisions against authorized canonical records"),
            "evidence_refs": [failures[0]["evidence_id"]] if failures else [],
            "requires_operator_authorization": True,
        },
        "provenance": {"e0_count": len(entries), "indexed_evidence_ids": [e["evidence_id"] for e in entries],
                       "all_source_digests": [e["stored_digest"] for e in entries]},
        "authority": {"read_scope": [project], "permitted_mutations": []},
    }
