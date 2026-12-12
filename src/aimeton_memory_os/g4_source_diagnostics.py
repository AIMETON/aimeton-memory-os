"""G4 diagnostic candidate; local trusted operator only, not a read grant.

No server/CLI integration, no repair, no mutation or context admission.
The only record-level output is for the public Issue #20 marker.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
import stat
from datetime import datetime, timezone
from pathlib import Path

from .continuity import payload_digest

MARKER_ID = "github:issue-comment:AIMETON/aimeton-memory-os:6525522492"
MARKER_REF = "https://api.github.com/repos/AIMETON/aimeton-memory-os/issues/comments/6525522492"
MARKER_ISSUE = "https://api.github.com/repos/AIMETON/aimeton-memory-os/issues/20"
MARKER_TIME = "2026-10-30T14:43:42Z"
MAX_TRACE_BYTES = 2 * 1024 * 1024
MAX_EVIDENCE_ROWS = 100_000
MAX_INVENTORY_FILES = 200_000


class DiagnosticBoundExceeded(ValueError):
    pass


def _watermark(conn):
    return tuple(conn.execute(
        "SELECT COUNT(*), COALESCE(MAX(rowid), 0) FROM evidence"
    ).fetchone())


def _inventory(root):
    # Include the checkpoint in stability detection, but not trace counts.
    result = {}
    for path in root.glob("*.json"):
        if len(result) >= MAX_INVENTORY_FILES:
            raise DiagnosticBoundExceeded("inventory_bound")
        s = path.lstat()
        result[path.name] = (s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns, s.st_mode, s.st_dev)
    return result


def _name(evidence_id):
    return hashlib.sha256(("evidence:" + evidence_id).encode("utf-8")).hexdigest() + ".json"


def _trace_matches(path, meta, evidence_id, digest):
    if not stat.S_ISREG(meta[4]) or meta[1] > MAX_TRACE_BYTES:
        return False
    try:
        # No raw trace contents or exception strings enter the receipt.
        import os
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as f:
            s = os.fstat(f.fileno())
            def identity(info):
                return (info.st_ino, info.st_size, info.st_mtime_ns, info.st_ctime_ns, info.st_mode, info.st_dev)
            if not stat.S_ISREG(s.st_mode) or identity(s) != meta:
                return False
            data = f.read(MAX_TRACE_BYTES + 1)
            if identity(os.fstat(f.fileno())) != meta:
                return False
        if len(data) > MAX_TRACE_BYTES:
            return False
        obj = json.loads(data)
        t = obj["trace"]
        return (t["trace_type"] == "amos.live-evidence"
                and t["source_evidence_id"] == evidence_id
                and t["source_digest"] == digest
                and obj["snapshot_id"] == "amos:live:evidence:" + digest)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def _marker(rows):
    if len(rows) != 1:
        return {"status": "MISSING_OR_DUPLICATE", "row_count": len(rows)}
    digest, kind, ref, object_id, observed, raw = rows[0]
    try:
        p = json.loads(raw)
        if not isinstance(p, dict) or payload_digest(p) != digest:
            return {"status": "DIGEST_MISMATCH", "row_count": 1}
        if (kind != "github.issue_comment" or ref != MARKER_REF
                or str(object_id) != "6525522492" or observed != MARKER_TIME
                or p.get("id") != 6525522492 or p.get("issue_url") != MARKER_ISSUE
                or p.get("created_at") != MARKER_TIME):
            return {"status": "SOURCE_IDENTITY_MISMATCH", "row_count": 1}
    except (ValueError, TypeError):
        return {"status": "INVALID_PAYLOAD", "row_count": 1}
    return {"status": "VERIFIED_RAW_E0", "row_count": 1,
            "evidence_id": MARKER_ID, "digest": digest,
            "source_ref": MARKER_REF, "observed_at": MARKER_TIME,
            "semantic_status": "SOURCE_ASSERTION_ONLY"}


def inspect_source_candidate(db_path, traces_path):
    """Read-only diagnostic, not a source acceptance or authorization decision.

    Paths must be supplied by an already authorized local operator.
    An unchanged before/after watermark is only an observed stability check,
    not a cross-store atomic snapshot or proof of historical completeness.
    """
    base = {"schema": "amos.g4.source-diagnostic-candidate.v1",
            "source_acceptance": "NOT_EVALUATED",
            "observer_authorization": "NOT_EVALUATED"}
    root = Path(traces_path)
    if not root.is_dir():
        return {**base, "status": "UNAVAILABLE"}
    try:
        initial = _inventory(root)
        uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=1.0)
        try:
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            before = _watermark(conn)
            if before[0] > MAX_EVIDENCE_ROWS:
                raise DiagnosticBoundExceeded("evidence_bound")
            evidence = conn.execute("SELECT evidence_id,digest FROM evidence").fetchall()
            target = conn.execute(
                "SELECT digest,source_type,source_ref,source_object_id,observed_at,payload_json "
                "FROM evidence WHERE evidence_id=?", (MARKER_ID,)
            ).fetchall()
            marker = _marker(target)
            expected = {_name(eid): (eid, digest) for eid, digest in evidence}
            checkpoint = ".shadow-processor-checkpoint.json"
            files = {k: v for k, v in initial.items() if k != checkpoint}
            missing = len(expected.keys() - files.keys())
            invalid = 0
            marker_trace = "MISSING"
            for name in expected.keys() & files.keys():
                eid, digest = expected[name]
                valid = _trace_matches(root / name, files[name], eid, digest)
                invalid += not valid
                if eid == MARKER_ID:
                    marker_trace = "MATCHED_STORED_DIGEST" if valid else "INVALID"
            marker["trace_identity"] = marker_trace
            conn.rollback()
            after = _watermark(conn)
        finally:
            conn.close()
        final = _inventory(root)
        if before != after or initial != final:
            return {**base, "status": "CONCURRENT_CHANGE_OR_DRIFT"}
        collisions = len(evidence) - len(expected)
        return {**base, "status": "OBSERVED_STABLE",
                "read_at_utc": datetime.now(timezone.utc).isoformat(),
                "watermark": list(before),
                "evidence_count": len(evidence), "trace_file_count": len(files),
                "missing_envelope_traces": missing, "invalid_envelope_traces": invalid,
                "unexpected_filename_count": len(files.keys() - expected.keys()),
                "expected_filename_collisions": collisions,
                "marker": marker}
    except DiagnosticBoundExceeded:
        return {**base, "status": "BOUNDED_LIMIT"}
    except (OSError, sqlite3.Error, ValueError, TypeError):
        return {**base, "status": "UNAVAILABLE_OR_INVALID"}
