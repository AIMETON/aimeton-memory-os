# Mission Context P0

Local operator only. The controller must reauthorize every request and supply subject, policy_version and allowed repositories. Only development evidence contributes. Timestamps require offsets. as_of is inclusive observation time, not an ingestion cutoff.

For stable traversal pass pagination.next_cursor as cursor with identical query and limit. Use a private random controller key of at least 32 bytes (CLI environment AMOS_CURSOR_KEY, --cursor). Never use a user-provided key. Without configuration the Python default lasts one process and the CLI omits the cursor. Tokens are signed, not encrypted. Expiry is 15 minutes from page one. Restart on scope or snapshot changes. Legacy offsets are live positions only. The additive v1 interface assumes append-only SQLite rowids and immutable digests. Each page still reconstructs the scoped history. No E0 migration.

Run PYTHONPATH=src python3 -m unittest discover -s tests -p test_mission_context.py
On 34611c7, synthetic holdout, offset timezone and late insert regressions failed. The revised focused suite passed 10 tests locally. No production data. Roll back via revert and suspend affected reads pending verification.
