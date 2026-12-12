# Incremental GitHub intake (AMOS #30, #36)

Candidate for the existing shadow CLI. Activity comments use the last committed
creation time minus one second as GitHub's updated-since filter. The original
creation/ID gate still determines eligibility. No comment edit history claim.

C02 development events and Actions retain pagination because a rerun of an
old workflow can change a deep page. Only a complete 100-item page with an
ETag can be reused after every eligible row was persisted. A 304 restores its
candidate maximum for the same query and cursor. Short pages, missing ETags,
and changed cursor bounds require normal reads. The SQLite table
github_page_checks_v1 is disposable acceleration state within the same
append-only database. Discard it if restoring evidence separately. Unresolved
variants still block completion even on 304. No token or raw response is cached.

Before acceptance compare cold and warm body bytes, calls, elapsed time,
terminal errors and evidence IDs against a full pass on a fixed source.
Expect fewer comment pages and potentially fewer downloaded bodies, no
reduction in event or Actions page requests. Without validators benefit
for those streams is zero. Live availability and performance unverified.
