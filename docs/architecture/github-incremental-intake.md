# Incremental GitHub intake (AMOS #30, #36)

Candidate for the existing shadow CLI. Activity comments use the last committed
creation time minus one second as GitHub's updated-since filter. The original
creation/ID gate still determines eligibility. No comment edit history claim.

C02 development events and Actions retain pagination because a rerun of an
old workflow can change a deep page. Only a complete 100-item page with an
ETag can be reused after every eligible row was persisted. A 304 restores its
candidate maximum for the same query with an equal or advanced cursor. Short pages, missing ETags,
and rewound cursor bounds require normal reads. The SQLite table
github_page_checks_v1 is disposable acceleration state within the same
append-only database. Discard it if restoring evidence separately. Unresolved
variants still block completion even on 304. No token or raw response is cached.

Before acceptance compare cold and warm body bytes, calls, elapsed time,
terminal errors and evidence IDs against a full pass on a fixed source.
Expect fewer comment pages and potentially fewer downloaded bodies, no
reduction in event or Actions page requests. Without validators benefit
for those streams is zero. Live availability and performance unverified.

## C02 pair comparison v1

The original E0, variant, historical classification and trace remain immutable.
For development C02 only, durable_unresolved counts remaining blockers after
recomputing both payload hashes, variant identity and original binding.
The per-pass unresolved counter still reports raw classifications.
A run title alone may vary with stable workflow, SHA, attempt, status and
all other fields. For issue events only the embedded open-to-merged PR
snapshot may advance (closed_at, merged_at, state, updated_at, comments,
draft to ready). Every other field including PR URLs must match.
This conveys no authority to infer a merge or success from a title or snapshot.
Removing this comparison restores historical blockers without rewriting E0.

The transfer counters cover attempted requests, successfully decoded gzip
pages, 304s and body bytes read to completion, excluding headers and partial
reads interrupted before read() returned. They do not measure total wire traffic.

## Updated PR window and mission view

Warm activity collection orders PRs by descending update time. Stop only
after consuming a page crossing below the committed timestamp or exhaustion.
Ties span pages. Bad observed order withholds the cursor. Events and Actions
retain deep revalidation because old workflows can be rerun.
The mission view groups versioned PRs and runs by partition, type and stable
numeric object ID. History, as-of queries and the evidence fingerprint retain
original IDs. A later successful attempt supersedes a failure of that run
only. A green check confers no mission or engineering acceptance.
