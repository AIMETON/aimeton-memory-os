#!/usr/bin/env python3
"""Run the read-only AMOS GitHub Shadow collector."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from aimeton_memory_os.collector import (  # noqa: E402
    GitHubReadOnlyClient, SQLiteShadowStore, collect_repository, collection_exit_code,
)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--repo", required=True)
    parser.add_argument("--db", required=True)
    parser.add_argument("--partition", default="development",
                        choices=["development","holdout_candidate","frozen_holdout"])
    parser.add_argument("--source-mode", default="issue_events_plus_comments",
                        choices=["issue_events_plus_comments","versioned_pull_snapshots_plus_comments","versioned_pull_snapshots","activity_stream"])
    args = parser.parse_args()

    client = GitHubReadOnlyClient()
    store = SQLiteShadowStore(args.db)
    try:
        result = collect_repository(
            args.repo,
            store,
            client,
            partition=args.partition,
            source_mode=args.source_mode,
        )
    finally:
        store.close()
    result["transport_retries"] = client.retries_used
    print(json.dumps(result, ensure_ascii=False, sort_keys=True))
    return collection_exit_code(result)


if __name__ == "__main__":
    raise SystemExit(main())
