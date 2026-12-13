from __future__ import annotations

import http.client
import json
import tempfile
import unittest
import urllib.error
from unittest.mock import MagicMock, patch
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aimeton_memory_os.collector import (SQLiteShadowStore, Cursor, PAGE_BUDGET,
                                        GitHubReadOnlyClient, MAX_COLLECTION_RETRIES,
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


    @staticmethod
    def _response(value):
        response = MagicMock()
        if isinstance(value, Exception):
            response.__enter__.return_value.read.side_effect = value
        else:
            response.__enter__.return_value.read.return_value = json.dumps(value).encode("utf-8")
        return response

    def test_interrupted_page_retried_exactly_without_using_partial_bytes(self):
        client = GitHubReadOnlyClient(token="fixture-token")
        partial = self._response(http.client.IncompleteRead(b'[{"private":', 50))
        complete = self._response([{"id": 8}])
        with patch("urllib.request.urlopen", side_effect=[partial, complete]) as opened, patch(
            "aimeton_memory_os.collector.time.sleep"
        ) as sleep:
            items = client.get_page("/repos/AIMETON/fixture/issues/events", 21)
        self.assertEqual(items, [{"id":8}])
        self.assertEqual(opened.call_count, 2)
        requests = [call.args[0] for call in opened.call_args_list]
        self.assertIs(requests[0], requests[1])
        self.assertEqual(requests[0].get_method(), "GET")
        self.assertIn("page=21", requests[0].full_url)
        self.assertEqual(client.retries_used, 1)
        self.assertEqual(sleep.call_count, 1)
        partial.__exit__.assert_called_once()
        complete.__exit__.assert_called_once()

    def test_exhausted_http_read_holds_cursor_and_continues_other_streams(self):
        stamp = "2026-12-12T12:00:00Z"
        repo = "AIMETON/Choke_ring_antenna"
        client = GitHubReadOnlyClient(token="fixture-token")
        page_one = [{"id":i, "created_at":stamp, "event":"closed"}
                    for i in range(1,101)]
        attempts = []
        def open_page(request, timeout):
            url = request.full_url
            if "/issues/events" in url:
                if url.endswith("page=1"):
                    return self._response(page_one)
                attempts.append(url)
                return self._response(http.client.IncompleteRead(b"private-incomplete", 100))
            if "/actions/runs" in url:
                return self._response({"workflow_runs":[{"id":200,
                    "created_at":stamp, "updated_at":stamp, "status":"completed",
                    "conclusion":"success"}]})
            return self._response([])
        with tempfile.TemporaryDirectory() as tmp:
            store = SQLiteShadowStore(Path(tmp) / "shadow.db")
            try:
                key = f"github:{repo}:issue_events"
                store.advance_cursor(key, Cursor(stamp,0))
                with patch("urllib.request.urlopen", side_effect=open_page), patch(
                    "aimeton_memory_os.collector.time.sleep"
                ):
                    result = collect_repository(repo,store,client,source_mode="activity_stream")
                self.assertEqual(len(attempts),3)
                self.assertEqual(len(set(attempts)),1)
                self.assertEqual(client.retries_used,2)
                self.assertEqual(collection_exit_code(result),23)
                self.assertFalse(result["complete"])
                self.assertEqual(result["streams"]["issue_events"]["failure_code"],"source_transport_error")
                self.assertEqual(store.get_cursor(key), Cursor(stamp,0))
                self.assertEqual(result["streams"]["workflow_runs"]["status"],"complete")
                self.assertEqual(store.count(),101)
                self.assertNotIn("private-incomplete",str(result))
            finally:
                store.close()

    def test_retry_budget_and_http_denial_do_not_loop(self):
        client = GitHubReadOnlyClient(token="fixture-token")
        with patch("urllib.request.urlopen", side_effect=lambda *a, **k:
                   self._response(http.client.IncompleteRead(b"partial",1))) as opened, patch(
            "aimeton_memory_os.collector.time.sleep"
        ):
            for page in range(1, 5):
                with self.assertRaises(http.client.IncompleteRead):
                    client.get_page("/repos/AIMETON/fixture/issues/events",page)
            self.assertEqual(client.retries_used,MAX_COLLECTION_RETRIES)
            self.assertEqual(opened.call_count,4+MAX_COLLECTION_RETRIES)
        fresh = GitHubReadOnlyClient(token="fixture-token")
        error = urllib.error.HTTPError("https://example.invalid",403,"denied",{},None)
        with patch("urllib.request.urlopen",side_effect=error) as opened, patch(
            "aimeton_memory_os.collector.time.sleep"
        ) as sleep:
            with self.assertRaises(urllib.error.HTTPError):
                fresh.get_page("/repos/AIMETON/fixture/issues/events",1)
            opened.assert_called_once()
            sleep.assert_not_called()
            self.assertEqual(fresh.retries_used,0)


    def test_representation_versions_preserve_originals_and_replay_traces(self):
        from aimeton_memory_os.live_shadow import process_shadow_store
        from aimeton_memory_os.mission_context import compile_mission_context
        repo = "AIMETON/Choke_ring_antenna"
        stamp = "2026-12-12T12:00:00Z"
        original_event = {"id": 101, "created_at": stamp, "event": "closed",
                          "issue": {"id": 17, "number": 7, "state": "closed", "title": "first"}}
        original_run = {"id": 201, "created_at": stamp, "updated_at": stamp,
                        "status": "completed", "conclusion": "success",
                        "repository": {"id": 5, "full_name": repo, "description": "old"}}
        event = {**original_event, "issue": {**original_event["issue"], "title": "later"}}
        run = {**original_run, "repository": {**original_run["repository"], "description": "new"}}
        class Source:
            def get_page(self, path, page, per_page=100):
                return ([event] if "/issues/events" in path else
                        [run] if "/actions/runs" in path else [])
        from aimeton_memory_os.collector import _event_envelope, _workflow_run_envelope
        with tempfile.TemporaryDirectory() as root:
            db, traces = Path(root)/"shadow.db", Path(root)/"traces"
            store = SQLiteShadowStore(db)
            try:
                originals = [_event_envelope(repo, original_event, partition="development"),
                             _workflow_run_envelope(repo, original_run, partition="development")]
                for item in originals:
                    store.append(item)
                process_shadow_store(db, traces)
                old_traces = {p.name:p.read_bytes() for p in traces.glob("*.json")
                              if not p.name.startswith(".")}
                result = collect_repository(repo,store,Source(),source_mode="activity_stream")
                self.assertTrue(result["complete"])
                self.assertEqual(result["appended"],2)
                self.assertEqual(store.count(),4)
                self.assertEqual(result["streams"]["issue_events"]["representation_variants"]["nested_context_only"],1)
                self.assertEqual(result["streams"]["workflow_runs"]["representation_variants"]["nested_context_only"],1)
                variants = [e for e in store.iter_envelopes() if e["source_type"] == "github.source_representation_variant"]
                self.assertEqual(len(variants),2)
                self.assertEqual({e["payload"]["original_digest"] for e in variants}, {e["digest"] for e in originals})
                self.assertEqual({e["payload"]["classification"] for e in variants},{"nested_context_only"})
                self.assertTrue(all(e in store.iter_envelopes() for e in originals))
                process_shadow_store(db,traces,verify_all=True)
                self.assertTrue(all((traces/n).read_bytes() == raw for n,raw in old_traces.items()))
                context = compile_mission_context(db,project=repo,authorized_repositories=[repo])
                self.assertEqual(sum(e["claim_status"]=="REPRESENTATION_ONLY_NOT_EVENT_AUTHORITY"
                                     for e in context["history"]),2)
                self.assertEqual(collect_repository(repo,store,Source(),source_mode="activity_stream")["appended"],0)
            finally:
                store.close()

    def test_semantic_conflict_retained_and_later_items_acquired_without_cursor_commit(self):
        from aimeton_memory_os.collector import _workflow_run_envelope, EvidenceCollision
        repo = "AIMETON/Choke_ring_antenna"
        stamp = "2026-12-12T12:00:00Z"
        old = {"id":10, "created_at":stamp, "updated_at":stamp, "status":"completed","conclusion":"success"}
        changed = {**old,"conclusion":"failure"}
        later = {**old,"id":11}
        class Source:
            rows = [changed,later]
            def get_page(self,path,page,per_page=100):
                return self.rows if "/actions/runs" in path else []
        with tempfile.TemporaryDirectory() as root:
            store = SQLiteShadowStore(Path(root)/"shadow.db")
            try:
                base = _workflow_run_envelope(repo,old,partition="development")
                store.append(base)
                with self.assertRaises(EvidenceCollision):
                    store.append(_workflow_run_envelope(repo,changed,partition="development"))
                source = Source()
                first = collect_repository(repo,store,source,source_mode="activity_stream")
                self.assertEqual(collection_exit_code(first),25)
                self.assertEqual(first["appended"],2)
                self.assertIsNone(store.get_cursor(f"github:{repo}:workflow_runs"))
                self.assertIn(base,store.iter_envelopes())
                self.assertEqual(first["streams"]["workflow_runs"]["representation_variants"]["durable_unresolved"],1)
                self.assertEqual(store.count(),3)
                again = collect_repository(repo,store,source,source_mode="activity_stream")
                self.assertEqual(again["appended"],0)
                source.rows = [old,later]  # disappearance is not adjudication
                final = collect_repository(repo,store,source,source_mode="activity_stream")
                self.assertEqual(collection_exit_code(final),25)
                self.assertIsNone(store.get_cursor(f"github:{repo}:workflow_runs"))
                self.assertEqual(store.count(),3)
            finally:
                store.close()


    def test_conditional_recovery_keeps_page_high_and_comment_ties(self):
        repo = "AIMETON/Choke_ring_antenna"
        stamp = "2026-12-01T10:00:00Z"
        runs = [{"id": i, "updated_at": stamp} for i in range(1, 101)]
        requests = []

        def fetch(request, timeout):
            url = request.full_url
            if "/issues/comments" in url:
                if requests:
                    self.assertIn("&since=2026-12-01T09:59:59Z", url)
                return self._response([{"id": 2 if requests else 1, "created_at": stamp}])
            if "/actions/runs" not in url:
                return self._response([])
            requests.append(request.get_header("If-none-match"))
            if len(requests) == 1:
                result = self._response({"workflow_runs": runs})
                result.__enter__.return_value.headers = {"ETag": '"abc"'}
                return result
            if len(requests) == 2:
                raise urllib.error.URLError("disconnected")
            if len(requests) == 3:
                raise urllib.error.HTTPError(url, 304, "unchanged", {}, None)
            return self._response({"workflow_runs": []})

        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen", side_effect=fetch):
            key = f"github:{repo}:workflow_runs"
            for attempt in range(2):
                store = SQLiteShadowStore(Path(tmp) / "shadow.db")
                try:
                    result = collect_repository(repo, store, GitHubReadOnlyClient("fixture"),
                                                source_mode="activity_stream")
                    self.assertEqual(result["complete"], bool(attempt))
                    self.assertEqual(store.get_cursor(key), Cursor(stamp, 100) if attempt else None)
                    self.assertEqual(store.count(), 101 + attempt)
                finally:
                    store.close()
            self.assertEqual(requests, [None, None, '"abc"', None])

    def test_malformed_page_cannot_install_validator(self):
        def fetch(request, timeout):
            if "/issues/events" not in request.full_url:
                return self._response([])
            self.assertIsNone(request.get_header("If-none-match"))
            result = self._response([{"id": 1, "created_at": "2026-01-01T00:00:00Z"}] + [{}] * 99)
            result.__enter__.return_value.headers = {"ETag": '"broken"'}
            return result

        with tempfile.TemporaryDirectory() as tmp, patch("urllib.request.urlopen", side_effect=fetch):
            store = SQLiteShadowStore(Path(tmp) / "shadow.db")
            try:
                for _ in range(2):
                    result = collect_repository("AIMETON/Choke_ring_antenna", store,
                                                GitHubReadOnlyClient("fixture"), source_mode="activity_stream")
                    self.assertFalse(result["complete"])
                    self.assertEqual(store.count(), 1)
            finally:
                store.close()

    def test_candidate_pairs_and_semantic_changes(self):
        from aimeton_memory_os.collector import _same_assertion
        stamp = "2026-12-01T10:00:00Z"
        run = dict(id=14, workflow_id=7, head_sha="a"*40, run_attempt=1, status="completed",
                   conclusion="success", updated_at=stamp, display_title="old")
        changed = dict(run, display_title="new")
        self.assertTrue(_same_assertion(run, changed, "github.workflow_run"))
        for key, value in dict(head_sha="b"*40, run_attempt=2, conclusion="failure",
                               id=15, status="queued", extra=True, workflow_id=8).items():
            self.assertFalse(_same_assertion(run, {**changed, key: value}, "github.workflow_run"))
        pr = dict(url="https://api.github.com/repos/AIMETON/Choke_ring_antenna/pulls/3", merged_at=None)
        issue = dict(id=2, number=3, state="open", closed_at=None, pull_request=pr, updated_at=stamp)
        event = dict(id=5, event="labeled", issue=issue, created_at=stamp)
        closed = dict(issue, state="closed", closed_at=stamp, pull_request=dict(pr, merged_at=stamp))
        self.assertTrue(_same_assertion(event, dict(event, issue=closed), "github.issue_event"))
        for key, value in dict(id=7, number=4, unknown=True, pull_request=dict(pr, url="other", merged_at=stamp)).items():
            self.assertFalse(_same_assertion(event, dict(event, issue={**closed, key: value}), "github.issue_event"))

    def test_variant_pair_requires_both_digests_and_original_identity(self):
        from aimeton_memory_os.collector import _workflow_run_envelope
        repo = "AIMETON/Choke_ring_antenna"
        run = dict(id=14, workflow_id=7, head_sha="a"*40, run_attempt=1, status="completed",
                   conclusion="success", updated_at="2026-12-01T10:00:00Z", display_title="old")
        with tempfile.TemporaryDirectory() as root:
            store = SQLiteShadowStore(Path(root) / "shadow.db")
            try:
                base = _workflow_run_envelope(repo, run, partition="development")
                store.append(base)
                store.preserve_representation(_workflow_run_envelope(
                    repo, dict(run, display_title="new"), partition="development"))
                v = next(x["payload"] for x in store.iter_envelopes() if x["source_type"].endswith("_variant"))
                args = ("github.workflow_run", "development", base["source_ref"], repo)
                self.assertTrue(store._checked_pair(v, *args))
                self.assertEqual(store.unresolved_representations(repo, args[0], args[1]), 0)
                self.assertEqual(store.count(), 2)
                self.assertEqual(v["classification"], "unresolved")
                store.db.execute("UPDATE evidence SET digest='bad' WHERE source_type=?", (args[0],))
                self.assertEqual(store.unresolved_representations(repo, args[0], args[1]), 1)
                store.db.rollback()
                for field in ("original_digest", "representation_digest", "original_source_object_id",
                              "source_reported_at", "original_evidence_id", "schema"):
                    self.assertFalse(store._checked_pair({**v, field: "bad"}, *args))
            finally:
                store.close()

    def test_compressed_retry_and_stats(self):
        import gzip
        client = GitHubReadOnlyClient("fixture")
        good = gzip.compress(b'[{"id":7}]')
        def response(data):
            result = MagicMock()
            result.__enter__.return_value.headers = {"Content-Encoding": "gzip"}
            result.__enter__.return_value.read.return_value = data
            return result
        with patch("urllib.request.urlopen", side_effect=[response(good[:-4]), response(good)]), patch("time.sleep"):
            self.assertEqual(client.get_page("/issues/events", 1), [{"id": 7}])
        self.assertEqual(client.stats, dict(requests=2, gzip_pages=1, unchanged_pages=0,
                                            body_bytes=2*len(good)-4))


    def test_warm_pull_window_spans_ties_and_rejects_bad_order(self):
        from aimeton_memory_os.collector import _recent_pulls
        client = MagicMock()
        t = "2026-12-01T00:00:00Z"
        old = "2026-11-30T00:00:00Z"
        group = [dict(id=i, updated_at=t) for i in range(100)]
        client.get_page.side_effect = [group, [dict(id=101, updated_at=t)] + [dict(id=i, updated_at=old) for i in range(99)]]
        items = list(_recent_pulls(client, "/pulls?direction=asc", Cursor(t,99)))
        self.assertEqual(items[100]["id"],101)
        self.assertEqual(client.get_page.call_count,2)
        self.assertIn("direction=desc",client.get_page.call_args.args[0])
        client.get_page.side_effect = [[dict(id=1,updated_at=old), group[0]]]
        with self.assertRaises(ValueError):
            list(_recent_pulls(client, "/pulls?direction=asc", Cursor(t,99)))


    def test_consumed_page_revalidation_after_forward_progress_and_rewind(self):
        from aimeton_memory_os.collector import _conditional_pages
        client = MagicMock(api_base="fixture")
        stamp = "2026-12-01T00:00:00Z"
        rows = [dict(id=i, updated_at=stamp) for i in range(100)]
        with tempfile.TemporaryDirectory() as root:
            store = SQLiteShadowStore(Path(root) / "shadow.db")
            try:
                def check(bound, response):
                    client.read_page.reset_mock()
                    client.read_page.side_effect = [response, ([], None)]
                    result = list(_conditional_pages(client, "/actions/runs", store, "updated_at", 2, bound))
                    return client.read_page.call_args_list[0].args[-1], result
                self.assertIsNone(check(Cursor(stamp,10), (rows,"tag"))[0])
                self.assertEqual(check(Cursor(stamp,99), (None,"tag")), ("tag", [Cursor(stamp,99)]))
                self.assertIsNone(check(Cursor(stamp,9), (rows,"new"))[0])
                self.assertIsNone(check(None, (rows,"reset"))[0])
                self.assertEqual(check(Cursor(stamp,100), (None,"reset"))[0], "reset")
                tag, changed = check(Cursor(stamp,101), ([dict(id=102,updated_at=stamp)],"other"))
                self.assertEqual((tag,changed[0]["id"]), ("reset",102))
            finally:
                store.close()


if __name__ == "__main__":
    unittest.main()
