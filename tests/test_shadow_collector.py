from __future__ import annotations

import tempfile
import unittest
import urllib.error
from unittest.mock import patch
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aimeton_memory_os.collector import (SQLiteShadowStore, Cursor, PAGE_BUDGET,
                                        collect_repository, collection_exit_code)


class FakeClient:
    def __init__(self, events, comments, pulls=None):
        self.events = events
        self.comments = comments
        self.pulls = pulls or []

    def get_page(self, path, page, per_page=100):
        if page > 1:
            return []
        if "/pulls" in path:
            return list(self.pulls)
        return list(self.comments if "comments" in path else self.events)


class ShadowCollectorTest(unittest.TestCase):
    def _events(self):
        return [
            {
                "id": 1001,
                "url": "https://api.github.com/repos/AIMETON/aimeton-memory-os/issues/events/1001",
                "event": "closed",
                "created_at": "2026-10-30T14:11:08Z",
            }
        ]

    def _comments(self):
        return [
            {
                "id": 2001,
                "url": "https://api.github.com/repos/AIMETON/aimeton-memory-os/issues/comments/2001",
                "body": "P0 accepted",
                "created_at": "2026-10-30T14:11:05Z",
            }
        ]

    def test_restart_is_idempotent_and_cursor_resumes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shadow.db"
            store = SQLiteShadowStore(path)
            first = collect_repository(
                "AIMETON/aimeton-memory-os",
                store,
                FakeClient(self._events(), self._comments()),
            )
            self.assertEqual(first["appended"], 2)
            self.assertEqual(store.count(), 2)
            store.close()

            restarted = SQLiteShadowStore(path)
            second = collect_repository(
                "AIMETON/aimeton-memory-os",
                restarted,
                FakeClient(self._events(), self._comments()),
            )
            self.assertEqual(second["appended"], 0)
            self.assertEqual(restarted.count(), 2)
            self.assertIsNotNone(restarted.get_cursor("github:AIMETON/aimeton-memory-os:issue_events"))
            restarted.close()

    def test_new_transition_is_appended_exactly_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shadow.db"
            store = SQLiteShadowStore(path)
            collect_repository(
                "AIMETON/aimeton-memory-os",
                store,
                FakeClient(self._events(), self._comments()),
            )
            events = self._events() + [{
                "id": 1002,
                "url": "https://api.github.com/repos/AIMETON/aimeton-memory-os/issues/events/1002",
                "event": "reopened",
                "created_at": "2026-10-30T14:20:00Z",
            }]
            result = collect_repository(
                "AIMETON/aimeton-memory-os",
                store,
                FakeClient(events, self._comments()),
            )
            self.assertEqual(result["appended"], 1)
            self.assertEqual(store.count(), 3)
            again = collect_repository(
                "AIMETON/aimeton-memory-os",
                store,
                FakeClient(events, self._comments()),
            )
            self.assertEqual(again["appended"], 0)
            self.assertEqual(store.count(), 3)
            store.close()

    def test_partition_is_persisted_at_ingestion(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteShadowStore(Path(tmp) / "shadow.db")
            collect_repository(
                "AIMETON/aimeton-memory-os",
                store,
                FakeClient(self._events(), self._comments()),
                partition="holdout_candidate",
            )
            partitions = {
                row[0] for row in store.db.execute(
                    "SELECT partition_name FROM evidence"
                ).fetchall()
            }
            self.assertEqual(partitions, {"holdout_candidate"})
            store.close()


    def test_private_source_mode_uses_pull_snapshots_and_independent_cursors(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "shadow.db"
            store = SQLiteShadowStore(path)
            collect_repository(
                "AIMETON/aimeton-memory-os",
                store,
                FakeClient(self._events(), self._comments()),
            )
            memory_ids = set(store.evidence_ids())
            choke_comment = {
                "id": 3001,
                "url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/issues/comments/3001",
                "issue_url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/issues/2",
                "body": "read-only engineering observation",
                "created_at": "2026-10-30T15:20:00Z",
                "author_association": "MEMBER",
                "user": {"login": "Dimar4713"},
            }
            pull = {
                "id": 4001,
                "number": 64,
                "url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/pulls/64",
                "state": "open",
                "updated_at": "2026-10-30T15:19:00Z",
                "user": {"login": "Dimar4713"},
            }
            result = collect_repository(
                "AIMETON/Choke_ring_antenna",
                store,
                FakeClient([], [choke_comment], [pull]),
                source_mode="versioned_pull_snapshots_plus_comments",
            )
            self.assertEqual(result["source_mode"], "versioned_pull_snapshots_plus_comments")
            self.assertEqual(result["appended"], 2)
            self.assertTrue(memory_ids <= set(store.evidence_ids()))
            self.assertIsNotNone(store.get_cursor("github:AIMETON/aimeton-memory-os:issue_events"))
            self.assertIsNotNone(store.get_cursor("github:AIMETON/Choke_ring_antenna:pull_snapshots"))
            self.assertIsNotNone(store.get_cursor("github:AIMETON/Choke_ring_antenna:issue_comments"))
            choke = [
                e for e in store.iter_envelopes()
                if "AIMETON/Choke_ring_antenna" in e["evidence_id"]
            ]
            self.assertEqual({e["source_type"] for e in choke}, {"github.pull_snapshot", "github.issue_comment"})
            self.assertEqual(
                next(e for e in choke if e["source_type"] == "github.pull_snapshot")["observed_at"],
                pull["updated_at"],
            )
            again = collect_repository(
                "AIMETON/Choke_ring_antenna",
                store,
                FakeClient([], [choke_comment], [pull]),
                source_mode="versioned_pull_snapshots_plus_comments",
            )
            self.assertEqual(again["appended"], 0)
            store.close()

    def test_pull_snapshot_state_change_appends_new_version(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteShadowStore(Path(tmp) / "shadow.db")
            opened = {
                "id": 4001,
                "number": 64,
                "url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/pulls/64",
                "state": "open",
                "updated_at": "2026-10-30T15:19:00Z",
                "user": {"login": "Dimar4713"},
            }
            collect_repository(
                "AIMETON/Choke_ring_antenna",
                store,
                FakeClient([], [], [opened]),
                source_mode="versioned_pull_snapshots_plus_comments",
            )
            closed = dict(opened)
            closed["state"] = "closed"
            closed["updated_at"] = "2026-10-30T15:29:00Z"
            result = collect_repository(
                "AIMETON/Choke_ring_antenna",
                store,
                FakeClient([], [], [closed]),
                source_mode="versioned_pull_snapshots_plus_comments",
            )
            snapshots = [
                e for e in store.iter_envelopes()
                if e["source_type"] == "github.pull_snapshot"
            ]
            self.assertEqual(result["appended"], 1)
            self.assertEqual(len(snapshots), 2)
            self.assertEqual([e["payload"]["state"] for e in snapshots], ["open", "closed"])
            store.close()


    def test_activity_stream_records_command_and_workflow_once(self):
        class ActivityClient(FakeClient):
            def get_page(self, path, page, per_page=100):
                if "/actions/runs" in path:
                    return [{
                        "id": 41155320060,
                        "url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/actions/runs/41155320060",
                        "event": "issue_comment", "status": "completed",
                        "conclusion": "success",
                        "created_at": "2026-10-31T01:25:57Z",
                        "updated_at": "2026-10-31T01:26:08Z",
                    }] if page == 1 else []
                return super().get_page(path, page, per_page)

        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteShadowStore(Path(tmp) / "shadow.db")
            comment = {
                "id": 6537145047,
                "url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/issues/comments/6537145047",
                "issue_url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/issues/2",
                "body": "C02 read-only verification",
                "created_at": "2026-10-31T01:25:53Z",
                "user": {"login": "Dimar4713"},
            }
            client = ActivityClient([], [comment], [])
            store.advance_cursor("github:AIMETON/Choke_ring_antenna:issue_comments",
                                 __import__("aimeton_memory_os.collector", fromlist=["Cursor"]).Cursor(
                                     "2026-10-31T02:00:00Z", 9999999999))
            first = collect_repository(
                "AIMETON/Choke_ring_antenna", store, client,
                source_mode="activity_stream",
            )
            self.assertEqual(first["appended"], 2)
            self.assertEqual({x["source_type"] for x in store.iter_envelopes()},
                             {"github.issue_comment", "github.workflow_run"})
            again = collect_repository(
                "AIMETON/Choke_ring_antenna", store, client,
                source_mode="activity_stream",
            )
            self.assertEqual(again["appended"], 0)
            self.assertIsNotNone(store.get_cursor(
                "github:AIMETON/Choke_ring_antenna:issue_comments_complete_v1"))
            self.assertIsNotNone(store.get_cursor(
                "github:AIMETON/Choke_ring_antenna:workflow_runs"))
            store.close()

    def test_pr_only_mode_excludes_partial_issue_comment_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteShadowStore(Path(tmp) / "shadow.db")
            partial_comment = {
                "id": 3001,
                "url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/issues/comments/3001",
                "issue_url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/issues/74",
                "body": "visible PR comment but not a complete Issues stream",
                "created_at": "2026-10-30T15:20:00Z",
                "author_association": "MEMBER",
                "user": {"login": "Dimar4713"},
            }
            pull = {
                "id": 4001,
                "number": 64,
                "url": "https://api.github.com/repos/AIMETON/Choke_ring_antenna/pulls/64",
                "state": "open",
                "updated_at": "2026-10-30T15:19:00Z",
                "user": {"login": "Dimar4713"},
            }
            result = collect_repository(
                "AIMETON/Choke_ring_antenna",
                store,
                FakeClient([], [partial_comment], [pull]),
                source_mode="versioned_pull_snapshots",
            )
            self.assertEqual(result["source_mode"], "versioned_pull_snapshots")
            self.assertEqual(result["appended"], 1)
            self.assertIsNotNone(store.get_cursor("github:AIMETON/Choke_ring_antenna:pull_snapshots"))
            self.assertIsNone(store.get_cursor("github:AIMETON/Choke_ring_antenna:issue_comments"))
            envelopes = store.iter_envelopes()
            self.assertEqual(len(envelopes), 1)
            self.assertEqual(envelopes[0]["source_type"], "github.pull_snapshot")
            store.close()


    def test_activity_pass_exceeds_old_ceiling_and_preserves_cursors(self):
        stamp = "2026-12-12T12:00:00Z"
        repo = "AIMETON/Choke_ring_antenna"

        class LargeClient:
            def __init__(self):
                self.pages = {}
            def get_page(self, path, page, per_page=100):
                if "/issues/events" in path:
                    stream, count = "issue_events", 2001
                elif "/actions/runs" in path:
                    stream, count = "workflow_runs", 14006
                else:
                    return []
                self.pages[stream] = page
                return [
                    {"id": i, "created_at": stamp, "updated_at": stamp,
                     "event": "closed", "status": "completed", "conclusion": "success"}
                    for i in range((page-1)*per_page+1, min(page*per_page,count)+1)
                ]

        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteShadowStore(Path(tmp) / "shadow.db")
            try:
                store.advance_cursor(f"github:{repo}:issue_events", Cursor(stamp, 2000))
                store.advance_cursor(f"github:{repo}:workflow_runs", Cursor(stamp, 14005))
                client = LargeClient()
                result = collect_repository(repo, store, client, source_mode="activity_stream")
                self.assertTrue(result["complete"])
                self.assertEqual(collection_exit_code(result), 0)
                self.assertEqual(client.pages, {"issue_events":21, "workflow_runs":141})
                self.assertEqual(store.count(), 2)
                self.assertEqual(store.get_cursor(f"github:{repo}:issue_events"), Cursor(stamp, 2001))
                self.assertEqual(store.get_cursor(f"github:{repo}:workflow_runs"), Cursor(stamp, 14006))
            finally:
                store.close()

    def test_partial_stream_does_not_advance_cursor_and_other_streams_continue(self):
        stamp = "2026-12-12T12:00:00Z"
        repo = "AIMETON/Choke_ring_antenna"

        class Client:
            def get_page(self, path, page, per_page=100):
                if "/issues/events" in path:
                    return [{"id": i, "created_at": stamp, "event":"closed"}
                            for i in range((page-1)*100+1, min(page*100,201)+1)]
                if "/actions/runs" in path and page == 1:
                    return [{"id": 1000, "created_at":stamp, "updated_at":stamp,
                             "status":"completed", "conclusion":"success"}]
                return []

        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteShadowStore(Path(tmp) / "shadow.db")
            try:
                key = f"github:{repo}:issue_events"
                store.advance_cursor(key, Cursor(stamp, 0))
                with patch.dict(PAGE_BUDGET, {"issue_events": 2}):
                    first = collect_repository(repo, store, Client(), source_mode="activity_stream")
                self.assertFalse(first["complete"])
                self.assertEqual(collection_exit_code(first), 20)
                self.assertEqual(first["streams"]["issue_events"]["failure_code"], "pagination_budget")
                self.assertEqual(first["streams"]["issue_events"]["appended"], 200)
                self.assertEqual(store.get_cursor(key), Cursor(stamp, 0))
                self.assertEqual(first["streams"]["workflow_runs"]["status"], "complete")
                self.assertEqual(store.count(), 201)
                second = collect_repository(repo, store, Client(), source_mode="activity_stream")
                self.assertTrue(second["complete"])
                self.assertEqual(second["appended"], 1)
                self.assertEqual(store.count(), 202)
                self.assertEqual(store.get_cursor(key), Cursor(stamp, 201))
            finally:
                store.close()

    def test_http_failure_classified_without_disclosing_error_and_does_not_stop_other_streams(self):
        stamp = "2026-12-12T12:00:00Z"
        repo = "AIMETON/Choke_ring_antenna"

        class Client:
            def get_page(self, path, page, per_page=100):
                if "/issues/comments" in path:
                    raise urllib.error.HTTPError("https://example.invalid/private", 403,
                                                  "private-error", {}, None)
                if "/issues/events" in path and page == 1:
                    return [{"id": 2, "created_at":stamp, "event":"closed"}]
                return []

        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteShadowStore(Path(tmp) / "shadow.db")
            try:
                result = collect_repository(repo, store, Client(), source_mode="activity_stream")
                self.assertFalse(result["complete"])
                self.assertEqual(collection_exit_code(result), 21)
                self.assertEqual(result["streams"]["issue_comments"]["failure_code"], "source_http_401_403_404")
                self.assertNotIn("private", str(result))
                self.assertIsNone(store.get_cursor(f"github:{repo}:issue_comments_complete_v1"))
                self.assertEqual(store.count(), 1)
                self.assertEqual(result["streams"]["issue_events"]["status"], "complete")
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
