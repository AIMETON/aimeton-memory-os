"""Read-only GitHub Shadow collector for AMOS LDC.

SPDX-License-Identifier: Apache-2.0
Copyright (c) 2026 AIMETON Project
"""

from __future__ import annotations

import gzip
import zlib
import http.client
import json
import os
import sqlite3
import time
import urllib.request
import urllib.error
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from .continuity import payload_digest
from pathlib import Path
from typing import Any, Iterable

from .ldc import make_evidence_envelope


@dataclass(frozen=True, order=True)
class Cursor:
    observed_at: str
    object_id: int


class EvidenceCollision(ValueError):
    """Existing immutable ID conflicts with the newly observed payload."""


class PaginationBudgetExceeded(RuntimeError):
    """The source pass is incomplete; its cursor must not advance."""


# Bounded recovery profile for the observed repository sizes, not an API
# completeness claim or a permanent architecture ceiling. Each stream has
# its own request budget and failure boundary.
PAGE_BUDGET = {
    "pull_snapshots": 32,
    "issue_comments": 32,
    "issue_events": 64,
    "workflow_runs": 192,
}
# Retry only interrupted idempotent GETs. Bound both a page and the whole
# collection client so a failing source cannot create an unbounded retry loop.
MAX_PAGE_ATTEMPTS = 3
MAX_COLLECTION_RETRIES = 6
RETRYABLE_READ_ERRORS = (http.client.IncompleteRead, http.client.RemoteDisconnected,
                         ConnectionResetError, TimeoutError)

FAILURE_EXIT = {
    "pagination_budget": 20,
    "source_http_401_403_404": 21,
    "source_http_error": 22,
    "source_transport_error": 23,
    "source_contract_error": 24,
    "immutable_evidence_collision": 25,
}


def source_failure_code(exc: Exception) -> str:
    if isinstance(exc, PaginationBudgetExceeded):
        return "pagination_budget"
    if isinstance(exc, EvidenceCollision):
        return "immutable_evidence_collision"
    if isinstance(exc, urllib.error.HTTPError):
        return "source_http_401_403_404" if exc.code in (401, 403, 404) else "source_http_error"
    if isinstance(exc, (urllib.error.URLError, http.client.HTTPException, TimeoutError, ConnectionError)):
        return "source_transport_error"
    return "source_contract_error"


def collection_exit_code(result: dict[str, Any]) -> int:
    if result["complete"]:
        return 0
    codes = {entry["failure_code"] for entry in result["streams"].values()
             if entry["status"] == "incomplete"}
    return FAILURE_EXIT[next(iter(codes))] if len(codes) == 1 else 26


REPRESENTATION_TYPE = "github.source_representation_variant"
# Only these nested context fields may change without changing the historical
# issue-event or workflow-run assertion. Unknown/top-level differences fail closed.
_ISSUE_CONTEXT_FIELDS = frozenset({
    "title", "body", "state", "state_reason", "locked", "active_lock_reason",
    "labels", "assignees", "assignee", "milestone", "comments", "updated_at",
    "closed_at", "reactions", "draft", "issue_field_values", "type",
})
_PROFILE_FIELDS = frozenset({"avatar_url", "gravatar_id", "user_view_type"})


def _stable_profile(value: Any) -> Any:
    if not isinstance(value, dict) or type(value.get("id")) is not int:
        return value
    return {k: v for k, v in value.items() if k not in _PROFILE_FIELDS}


def _event_or_run_projection(payload: dict[str, Any], typ: str) -> dict[str, Any]:
    result = dict(payload)
    for name in ("actor", "triggering_actor"):
        if name in result:
            result[name] = _stable_profile(result[name])
    if typ == "github.issue_event":
        issue = result.get("issue")
        if (isinstance(issue, dict) and type(issue.get("id")) is int
                and type(issue.get("number")) is int):
            result["issue"] = {k: v for k, v in issue.items() if k not in _ISSUE_CONTEXT_FIELDS}
    if typ == "github.workflow_run":
        for name in ("repository", "head_repository"):
            repo = result.get(name)
            if (isinstance(repo, dict) and type(repo.get("id")) is int
                    and isinstance(repo.get("full_name"), str) and repo["full_name"]):
                stable = {k: v for k, v in repo.items() if k != "description"}
                if "owner" in stable:
                    stable["owner"] = _stable_profile(stable["owner"])
                result[name] = stable
    return result


def _same_assertion(old: dict, new: dict, typ: str) -> bool:
    """Compare only the observed presentation deltas. Preserve both raw payloads."""
    if type(old.get("id")) is not int or old["id"] <= 0:
        return False
    if typ == "github.workflow_run":
        if not all(isinstance(obj.get("display_title"), str) for obj in (old, new)):
            return False
        if not all(old.get(key) for key in ("workflow_id", "head_sha", "run_attempt", "status", "updated_at")):
            return False
        return payload_digest({**old, "display_title": new["display_title"]}) == payload_digest(new)
    if typ != "github.issue_event" or not old.get("event") or not old.get("created_at"):
        return False
    left, right = old.get("issue"), new.get("issue")
    if not isinstance(left, dict) or not isinstance(right, dict):
        return False
    if not all(type(left.get(k)) is int and left[k] > 0 for k in ("id", "number")):
        return False
    pr, merged = left.get("pull_request"), right.get("pull_request")
    if not isinstance(pr, dict) or not isinstance(merged, dict) or not pr.get("url"):
        return False
    if left.get("state") != "open" or right.get("state") != "closed":
        return False
    if "merged_at" not in pr or pr["merged_at"] is not None or not merged.get("merged_at"):
        return False
    if "closed_at" not in left or left["closed_at"] is not None or not right.get("closed_at"):
        return False
    try:
        for stamp in (right["closed_at"], merged["merged_at"], left["updated_at"], right["updated_at"]):
            if not isinstance(stamp, str) or len(stamp) != 20:
                return False
            datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, KeyError):
        return False
    if right["updated_at"] < left["updated_at"]:
        return False
    for obj in (left, right):
        if "draft" in obj and type(obj["draft"]) is not bool:
            return False
        if "comments" in obj and (type(obj["comments"]) is not int or obj["comments"] < 0):
            return False
    if left.get("draft") != right.get("draft") and right.get("draft") is not False:
        return False
    projected = dict(left)
    for key in ("state", "updated_at", "closed_at", "comments", "draft"):
        if key in left and key in right:
            projected[key] = right[key]
    projected["pull_request"] = {**pr, "merged_at": merged["merged_at"]}
    return payload_digest({**old, "issue": projected}) == payload_digest(new)


class SQLiteShadowStore:
    """Durable append-only E0 store plus resumable stream cursors."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(self.path)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS evidence (
                evidence_id TEXT PRIMARY KEY,
                digest TEXT NOT NULL,
                partition_name TEXT NOT NULL,
                source_type TEXT NOT NULL,
                source_ref TEXT NOT NULL,
                source_object_id TEXT NOT NULL,
                observed_at TEXT NOT NULL,
                payload_json TEXT NOT NULL
            )
        """)
        self.db.execute("""
            CREATE TABLE IF NOT EXISTS cursors (
                stream_key TEXT PRIMARY KEY,
                observed_at TEXT NOT NULL,
                object_id INTEGER NOT NULL
            )
        """)
        self.db.commit()

    def close(self) -> None:
        self.db.close()

    def append(self, envelope: dict[str, Any]) -> bool:
        row = self.db.execute(
            "SELECT digest FROM evidence WHERE evidence_id = ?",
            (envelope["evidence_id"],),
        ).fetchone()
        if row:
            if row[0] != envelope["digest"]:
                raise EvidenceCollision(f"immutable evidence collision: {envelope['evidence_id']}")
            return False
        self.db.execute(
            """
            INSERT INTO evidence (
                evidence_id,digest,partition_name,source_type,source_ref,
                source_object_id,observed_at,payload_json
            ) VALUES (?,?,?,?,?,?,?,?)
            """,
            (
                envelope["evidence_id"],
                envelope["digest"],
                envelope["partition"],
                envelope["source_type"],
                envelope["source_ref"],
                envelope["source_object_id"],
                envelope["observed_at"],
                json.dumps(envelope["payload"], ensure_ascii=False, sort_keys=True),
            ),
        )
        self.db.commit()
        return True

    def preserve_representation(self, envelope: dict[str, Any]) -> tuple[bool, str]:
        """Retain a conflicting raw observation; never replace the original row.

        This recovery policy is deliberately narrow: only the two observed C02
        streams call it. A corrupted original or changed envelope identity is
        not an admissible representation variation.
        """
        row = self.db.execute(
            "SELECT digest,partition_name,source_type,source_ref,source_object_id,observed_at,payload_json "
            "FROM evidence WHERE evidence_id=?", (envelope["evidence_id"],)
        ).fetchone()
        if row is None:
            raise EvidenceCollision("original evidence unavailable")
        old_digest, partition, typ, ref, oid, observed, raw = row
        old = json.loads(raw)
        new = envelope["payload"]
        if (not isinstance(old, dict) or not isinstance(new, dict)
                or payload_digest(old) != old_digest or payload_digest(new) != envelope["digest"]
                or (partition, typ, ref, oid, observed) !=
                tuple(envelope[k] for k in ("partition", "source_type", "source_ref",
                                             "source_object_id", "observed_at"))
                or typ not in {"github.issue_event", "github.workflow_run"}):
            raise EvidenceCollision("original evidence identity or integrity mismatch")
        if old_digest == envelope["digest"]:
            return False, "identical"
        classification = ("nested_context_only" if
            payload_digest(_event_or_run_projection(old, typ)) ==
            payload_digest(_event_or_run_projection(new, typ)) else "unresolved")
        representation = {
            "schema": "amos.github.representation-variant.v1",
            "original_evidence_id": envelope["evidence_id"],
            "original_digest": old_digest,
            "original_source_type": typ,
            "original_source_object_id": oid,
            "source_reported_at": observed,
            "representation_digest": envelope["digest"],
            "classification": classification,
            "acquisition_clock": "host_wall_observation_not_trusted_time",
            "raw_representation": new,
        }
        variant_key = payload_digest([envelope["evidence_id"], envelope["digest"]])
        variant = make_evidence_envelope(
            evidence_id=f"github:representation-variant:v1:{variant_key}",
            source_type=REPRESENTATION_TYPE, source_ref=ref,
            source_object_id=f"{oid}@representation:{variant_key}",
            observed_at=datetime.now(timezone.utc).isoformat(timespec="microseconds"),
            payload=representation, partition=partition,
        )
        return self.append(variant), classification

    def _checked_pair(self, v: dict, typ: str, partition: str, ref: str, repo: str) -> bool:
        """Recompute the binding from the immutable original and variant."""
        row = self.db.execute(
            "SELECT digest,source_object_id,observed_at,payload_json FROM evidence "
            "WHERE evidence_id=? AND source_type=? AND partition_name=? AND source_ref=?",
            (v.get("original_evidence_id"), typ, partition, ref)).fetchone()
        if row is None:
            return False
        digest, oid, stamp, raw = row
        old, new = json.loads(raw), v.get("raw_representation")
        if not isinstance(old, dict) or not isinstance(new, dict):
            return False
        if (v.get("schema") != "amos.github.representation-variant.v1"
                or v.get("original_digest") != digest or payload_digest(old) != digest
                or v.get("representation_digest") != payload_digest(new)
                or v.get("original_source_object_id") != oid or v.get("source_reported_at") != stamp):
            return False
        make = _event_envelope if typ == "github.issue_event" else _workflow_run_envelope
        try:
            expected = make(repo, old, partition=partition)
        except (ValueError, KeyError, TypeError):
            return False
        return (expected["evidence_id"] == v["original_evidence_id"]
                and expected["source_ref"] == ref and expected["source_object_id"] == oid
                and expected["observed_at"] == stamp and _same_assertion(old, new, typ))

    def unresolved_representations(self, repo: str, typ: str, partition: str) -> int:
        # Derived C02 comparison v1. Neither disappearance nor a new page
        # validator resolves an observation. Recheck both immutable rows.
        count = 0
        prefix = f"https://api.github.com/repos/{repo}/"
        for ref, raw, eid, stored, oid in self.db.execute(
                "SELECT source_ref,payload_json,evidence_id,digest,source_object_id "
                "FROM evidence WHERE source_type=? AND partition_name=?",
                (REPRESENTATION_TYPE, partition)):
            if str(ref).startswith(prefix):
                item = json.loads(raw)
                if item.get("original_source_type") == typ and item.get("classification") == "unresolved":
                    key = payload_digest([item.get("original_evidence_id"), item.get("representation_digest")])
                    if (repo == "AIMETON/Choke_ring_antenna" and partition == "development"
                            and typ in {"github.issue_event", "github.workflow_run"}
                            and eid == f"github:representation-variant:v1:{key}"
                            and oid == f"{item.get('original_source_object_id')}@representation:{key}"
                            and stored == payload_digest(item)
                            and self._checked_pair(item, typ, partition, ref, repo)):
                        continue
                    count += 1
        return count

    def count(self) -> int:
        return int(self.db.execute("SELECT COUNT(*) FROM evidence").fetchone()[0])

    def evidence_ids(self) -> list[str]:
        return [row[0] for row in self.db.execute(
            "SELECT evidence_id FROM evidence ORDER BY observed_at, source_object_id"
        ).fetchall()]

    def iter_envelopes(self) -> list[dict[str, Any]]:
        rows = self.db.execute(
            """
            SELECT evidence_id,digest,partition_name,source_type,source_ref,
                   source_object_id,observed_at,payload_json
            FROM evidence
            ORDER BY observed_at, source_object_id
            """
        ).fetchall()
        return [
            {
                "evidence_id": row[0],
                "layer": "E0",
                "digest": row[1],
                "partition": row[2],
                "source_type": row[3],
                "source_ref": row[4],
                "source_object_id": row[5],
                "observed_at": row[6],
                "payload": json.loads(row[7]),
            }
            for row in rows
        ]

    def get_cursor(self, stream_key: str) -> Cursor | None:
        row = self.db.execute(
            "SELECT observed_at, object_id FROM cursors WHERE stream_key = ?",
            (stream_key,),
        ).fetchone()
        return Cursor(row[0], int(row[1])) if row else None

    def advance_cursor(self, stream_key: str, cursor: Cursor) -> None:
        current = self.get_cursor(stream_key)
        if current is not None and cursor <= current:
            return
        self.db.execute(
            """
            INSERT INTO cursors(stream_key,observed_at,object_id)
            VALUES(?,?,?)
            ON CONFLICT(stream_key) DO UPDATE SET
              observed_at=excluded.observed_at,
              object_id=excluded.object_id
            """,
            (stream_key, cursor.observed_at, cursor.object_id),
        )
        self.db.commit()


class GitHubReadOnlyClient:
    """Minimal stdlib GitHub REST reader. No mutation methods exist by design."""

    def __init__(self, token: str | None = None, api_base: str = "https://api.github.com") -> None:
        self.token = token or os.environ.get("GH_TOKEN")
        self.api_base = api_base.rstrip("/")
        self.retries_used = 0
        self.stats = {"requests": 0, "gzip_pages": 0, "unchanged_pages": 0, "body_bytes": 0}

    def get_page(self, path: str, page: int, per_page: int = 100) -> list[dict[str, Any]]:
        items, _ = self.read_page(path, page, per_page, None)
        if items is None:
            raise ValueError("unexpected unconditional 304")
        return items

    def read_page(self, path: str, page: int, per_page: int,
                  etag: str | None) -> tuple[list[dict[str, Any]] | None, str | None]:
        sep = "&" if "?" in path else "?"
        url = f"{self.api_base}{path}{sep}per_page={per_page}&page={page}"
        headers = {
            "Accept": "application/vnd.github+json",
            "Accept-Encoding": "gzip",
            "User-Agent": "AIMETON-AMOS-Shadow-Collector",
        }
        if etag:
            headers["If-None-Match"] = etag
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        request = urllib.request.Request(url, headers=headers, method="GET")
        for attempt in range(MAX_PAGE_ATTEMPTS):
            try:
                # A partially received body is never decoded or appended.
                # Reissue exactly the same GET, without changing its page.
                self.stats["requests"] += 1
                with urllib.request.urlopen(request, timeout=30) as response:
                    if response.headers.get("Content-Encoding") == "gzip":
                        import io
                        encoded = response.read()
                        self.stats["body_bytes"] += len(encoded)
                        with gzip.GzipFile(fileobj=io.BytesIO(encoded)) as body:
                            raw = body.read(32 * 1024 * 1024 + 1)
                        self.stats["gzip_pages"] += 1
                        if not raw or len(raw) > 32 * 1024 * 1024:
                            raise ValueError("invalid gzip page size")
                    else:
                        raw = response.read()
                        self.stats["body_bytes"] += len(raw)
                    validator = response.headers.get("ETag")
                break
            except urllib.error.HTTPError as error:
                if error.code != 304 or not etag:
                    raise
                self.stats["unchanged_pages"] += 1
                error.close()
                return None, etag
            except (gzip.BadGzipFile, EOFError, zlib.error) as error:
                if attempt + 1 >= MAX_PAGE_ATTEMPTS or self.retries_used >= MAX_COLLECTION_RETRIES:
                    raise ConnectionError("broken compressed page") from error
                self.retries_used += 1
                time.sleep(0.25 * (2 ** attempt))
            except RETRYABLE_READ_ERRORS:
                if (attempt + 1 >= MAX_PAGE_ATTEMPTS
                        or self.retries_used >= MAX_COLLECTION_RETRIES):
                    raise
                self.retries_used += 1
                time.sleep(0.25 * (2 ** attempt))
        payload = json.loads(raw.decode("utf-8"))
        if "/actions/runs" in path and isinstance(payload, dict):
            payload = payload.get("workflow_runs")
        if not isinstance(payload, list):
            raise ValueError(f"expected GitHub list response for {path}")
        return payload, validator if isinstance(validator, str) else None


def _conditional_pages(client: GitHubReadOnlyClient, path: str, store: SQLiteShadowStore,
                       field: str, budget: int, cursor: Cursor | None) -> Iterable[dict[str, Any] | Cursor]:
    """A fully consumed page covers the same or a narrower eligibility window."""
    db = store.db
    db.execute("""CREATE TABLE IF NOT EXISTS github_page_checks_v1 (
        page_key TEXT PRIMARY KEY, lower_bound TEXT NOT NULL, etag TEXT NOT NULL,
        high_time TEXT NOT NULL, high_id INTEGER NOT NULL)""")
    bound = json.dumps([cursor.observed_at, cursor.object_id] if cursor else None)
    for page in range(1, budget + 1):
        key = json.dumps([client.api_base, path, field, page, 100, "development"])
        saved = db.execute(
            "SELECT etag,high_time,high_id,lower_bound FROM github_page_checks_v1 WHERE page_key=?",
            (key,)).fetchone()
        if saved and saved[3] != bound:
            # At the old bound all rows above it were consumed. On forward
            # progress eligibility only shrinks. Reset/rewind must re-read.
            try:
                prior = json.loads(saved[3])
                reusable = cursor is not None and (prior is None or (
                    isinstance(prior, list) and len(prior) == 2
                    and isinstance(prior[0], str) and type(prior[1]) is int
                    and Cursor(*prior) <= cursor))
            except (TypeError, ValueError):
                reusable = False
            if not reusable:
                saved = None
        items, etag = client.read_page(path, page, 100, saved[0] if saved else None)
        if items is None:
            if not saved:
                raise ValueError("missing page validator")
            yield Cursor(saved[1], saved[2])
            continue
        yield from items
        # The consumer has persisted every eligible observation. A failure
        # midway through a page must never checkpoint its unread suffix.
        if len(items) < 100:
            return
        if etag and len(items) == 100:
            high = max(_cursor_for(item, field) for item in items)
            with db:
                db.execute("INSERT OR REPLACE INTO github_page_checks_v1 VALUES (?,?,?,?,?)",
                           (key, bound, etag, high.observed_at, high.object_id))
    raise PaginationBudgetExceeded("source pagination budget exhausted")


def _iter_pages(client: Any, path: str, *, max_pages: int = 20) -> Iterable[dict[str, Any]]:
    for page in range(1, max_pages + 1):
        items = client.get_page(path, page, 100)
        for item in items:
            yield item
        if len(items) < 100:
            return
    raise PaginationBudgetExceeded("source pagination budget exhausted")


def _recent_pulls(client: GitHubReadOnlyClient, path: str, cursor: Cursor) -> Iterable[dict[str, Any]]:
    """Only PRs support explicit descending updated order. Never use for Actions."""
    previous = None
    for page in range(1, PAGE_BUDGET["pull_snapshots"] + 1):
        items = client.get_page(path.replace("direction=asc", "direction=desc"), page, 100)
        for item in items:
            stamp = item["updated_at"]
            datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")
            if previous is not None and stamp > previous:
                raise ValueError("non-monotone updated order")
            previous = stamp
            yield item
        # A tie can span pages and include higher IDs on the next page.
        if len(items) < 100 or previous < cursor.observed_at:
            return
    raise PaginationBudgetExceeded("pull update window exceeds budget")


def _cursor_for(item: dict[str, Any], timestamp_field: str = "created_at") -> Cursor:
    return Cursor(str(item[timestamp_field]), int(item["id"]))


def _after(cursor: Cursor | None, item: dict[str, Any], timestamp_field: str = "created_at") -> bool:
    return cursor is None or _cursor_for(item, timestamp_field) > cursor


def _event_envelope(repo: str, item: dict[str, Any], *, partition: str) -> dict[str, Any]:
    return make_evidence_envelope(
        evidence_id=f"github:issue-event:{repo}:{item['id']}",
        source_type="github.issue_event",
        source_ref=str(item.get("url") or f"https://api.github.com/repos/{repo}/issues/events/{item['id']}"),
        source_object_id=str(item["id"]),
        observed_at=str(item["created_at"]),
        payload=item,
        partition=partition,
    )


def _comment_envelope(repo: str, item: dict[str, Any], *, partition: str) -> dict[str, Any]:
    return make_evidence_envelope(
        evidence_id=f"github:issue-comment:{repo}:{item['id']}",
        source_type="github.issue_comment",
        source_ref=str(item.get("url") or f"https://api.github.com/repos/{repo}/issues/comments/{item['id']}"),
        source_object_id=str(item["id"]),
        observed_at=str(item["created_at"]),
        payload=item,
        partition=partition,
    )


def _pull_snapshot_envelope(repo: str, item: dict[str, Any], *, partition: str) -> dict[str, Any]:
    updated_at = str(item["updated_at"])
    return make_evidence_envelope(
        evidence_id=f"github:pull-snapshot:{repo}:{item['id']}:{updated_at}",
        source_type="github.pull_snapshot",
        source_ref=str(item.get("url") or f"https://api.github.com/repos/{repo}/pulls/{item['number']}"),
        source_object_id=f"{item['id']}@{updated_at}",
        observed_at=updated_at,
        payload=item,
        partition=partition,
    )


def _workflow_run_envelope(repo: str, item: dict[str, Any], *, partition: str) -> dict[str, Any]:
    updated_at = str(item["updated_at"])
    return make_evidence_envelope(
        evidence_id=f"github:workflow-run:{repo}:{item['id']}:{updated_at}",
        source_type="github.workflow_run",
        source_ref=str(item.get("url") or f"https://api.github.com/repos/{repo}/actions/runs/{item['id']}"),
        source_object_id=f"{item['id']}@{updated_at}",
        observed_at=updated_at,
        payload=item,
        partition=partition,
    )


def collect_repository(
    repo: str,
    store: SQLiteShadowStore,
    client: Any,
    *,
    partition: str = "development",
    source_mode: str = "issue_events_plus_comments",
) -> dict[str, Any]:
    if partition not in {"development", "holdout_candidate", "frozen_holdout"}:
        raise ValueError("invalid evaluation partition")
    if source_mode == "issue_events_plus_comments":
        streams = [
            ("issue_events", f"/repos/{repo}/issues/events", _event_envelope, "created_at"),
            ("issue_comments", f"/repos/{repo}/issues/comments?sort=created&direction=asc", _comment_envelope, "created_at"),
        ]
    elif source_mode == "versioned_pull_snapshots_plus_comments":
        streams = [
            ("pull_snapshots", f"/repos/{repo}/pulls?state=all&sort=updated&direction=asc", _pull_snapshot_envelope, "updated_at"),
            ("issue_comments", f"/repos/{repo}/issues/comments?sort=created&direction=asc", _comment_envelope, "created_at"),
        ]
    elif source_mode == "activity_stream":
        streams = [
            ("pull_snapshots", f"/repos/{repo}/pulls?state=all&sort=updated&direction=asc", _pull_snapshot_envelope, "updated_at"),
            ("issue_comments", f"/repos/{repo}/issues/comments?sort=created&direction=asc", _comment_envelope, "created_at"),
            ("issue_events", f"/repos/{repo}/issues/events", _event_envelope, "created_at"),
            ("workflow_runs", f"/repos/{repo}/actions/runs?exclude_pull_requests=false", _workflow_run_envelope, "updated_at"),
        ]
    elif source_mode == "versioned_pull_snapshots":
        streams = [
            ("pull_snapshots", f"/repos/{repo}/pulls?state=all&sort=updated&direction=asc", _pull_snapshot_envelope, "updated_at"),
        ]
    else:
        raise ValueError("invalid GitHub source mode")

    result: dict[str, Any] = {
        "repository": repo,
        "partition": partition,
        "source_mode": source_mode,
        "streams": {},
        "appended": 0,
        "complete": True,
    }
    for name, path, envelope_fn, timestamp_field in streams:
        # A legacy private comment cursor may reflect partial token visibility.
        # Re-read complete history once under the newly accepted Issues scope;
        # immutable E0 IDs deduplicate any previously captured comments.
        cursor_name = "issue_comments_complete_v1" if source_mode == "activity_stream" and name == "issue_comments" else name
        stream_key = f"github:{repo}:{cursor_name}"
        cursor = store.get_cursor(stream_key)
        appended = 0
        # GitHub filters by last update. A new comment cannot be updated
        # before creation. Include ties and keep the original ID gate.
        if (name == "issue_comments" and source_mode == "activity_stream" and cursor
                and type(client) is GitHubReadOnlyClient and cursor.observed_at.endswith("Z")):
            try:
                start = datetime.fromisoformat(cursor.observed_at[:-1]) - timedelta(seconds=1)
            except (ValueError, OverflowError):
                pass  # legacy cursor: retain unfiltered traversal
            else:
                path += "&since=" + start.isoformat(timespec="seconds") + "Z"
        newest = cursor
        failure = None
        variant_counts = {"nested_context_only": 0, "unresolved": 0}
        variant_policy = (repo == "AIMETON/Choke_ring_antenna" and partition == "development"
                          and name in {"issue_events", "workflow_runs"})
        try:
            pages = (_conditional_pages(client, path, store, timestamp_field, PAGE_BUDGET[name], cursor)
                     if variant_policy and type(client) is GitHubReadOnlyClient
                     else _iter_pages(client, path, max_pages=PAGE_BUDGET[name]))
            if (name == "pull_snapshots" and cursor and source_mode == "activity_stream"
                    and type(client) is GitHubReadOnlyClient):
                datetime.strptime(cursor.observed_at, "%Y-%m-%dT%H:%M:%SZ")
                pages = _recent_pulls(client, path, cursor)
            for item in pages:
                if isinstance(item, Cursor):
                    if newest is None or item > newest:
                        newest = item
                    continue
                candidate = _cursor_for(item, timestamp_field)
                if not _after(cursor, item, timestamp_field):
                    continue
                envelope = envelope_fn(repo, item, partition=partition)
                try:
                    if store.append(envelope):
                        appended += 1
                except EvidenceCollision:
                    if not variant_policy:
                        raise
                    inserted, classification = store.preserve_representation(envelope)
                    appended += int(inserted)
                    if classification in variant_counts:
                        variant_counts[classification] += 1
                    # Continue acquiring later observations; unresolved
                    # conflicts still withhold the committed stream cursor.
                if newest is None or candidate > newest:
                    newest = candidate
        except (PaginationBudgetExceeded, EvidenceCollision, urllib.error.URLError,
                http.client.HTTPException, TimeoutError, ConnectionError, ValueError,
                KeyError, TypeError, AttributeError) as exc:
            # Partial E0 writes remain immutable and are deduplicated on retry.
            # Do not publish a new high-water cursor for an incomplete pass.
            # Do not catch SQLite/storage failures here.
            failure = source_failure_code(exc)
        unresolved = 0
        if variant_policy:
            typ = "github.issue_event" if name == "issue_events" else "github.workflow_run"
            unresolved = store.unresolved_representations(repo, typ, partition)
            if unresolved and failure is None:
                failure = "immutable_evidence_collision"
        if failure is None and newest is not None:
            store.advance_cursor(stream_key, newest)
        committed = store.get_cursor(stream_key)
        entry = {
            "appended": appended,
            "status": "complete" if failure is None else "incomplete",
            "page_budget": PAGE_BUDGET[name],
            "cursor": None if committed is None else {
                "observed_at": committed.observed_at,
                "object_id": committed.object_id,
            },
        }
        if variant_policy:
            entry["representation_variants"] = {
                **variant_counts, "durable_unresolved": unresolved,
            }
        if failure is not None:
            result["complete"] = False
            entry["failure_code"] = failure
        result["streams"][name] = entry
        result["appended"] += appended
    if type(client) is GitHubReadOnlyClient:
        result["transfer"] = dict(client.stats)
    return result
