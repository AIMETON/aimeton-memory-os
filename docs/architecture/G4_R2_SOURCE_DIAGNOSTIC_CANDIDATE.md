# G4 R2 source diagnosis candidate — 2026-12-08

Status: DRAFT / NOT LIVE ACCEPTED. Refs #53, #36; Commander #47 R2,
Infrastructure #822 and #1030, Site #58. Baseline AMOS main
`e1f4e4248db6cd4c734a589e81b99f34ebfc6f20`.

## Observed failure and falsification

Infrastructure [run 48066240975 / job 147476917054](https://github.com/AIMETON/aimeton-infrastructure/actions/runs/48066240975/job/147476917054)
failed at the global source gate (3802 trace files, 25057 E0 records).
The existing gate precedes exact-marker reading; it remains unchanged.
Counts alone neither prove missing individual records nor identify the
processor failure. A count-equal set can still contain unrelated traces.
The processor replays immutable traces in sequence and fails closed on
a different payload at an existing filename; collision, lag, interrupted
cycle, or source drift are hypotheses, not established root causes.

## Proposed local diagnostic (no live capability enabled)

`g4_source_diagnostics.inspect_source_candidate` is an unintegrated
library candidate for tests/review, not an installed command, route,
new privilege, source admission gate, or permission to access E0.
An already authorized local operator must approve any eventual embedding
and verify the installed SHA separately. No production execution in this PR.

Read E0 in one SQLite mode=ro/query_only transaction; check fixed public
Issue #20 marker 6525522492 against raw payload digest and source identity.
Compare deterministic expected envelope filenames and trace identity/digest
to actual files; exclude checkpoint from file count. Extra filenames may
be legitimate decision/dispatch chains; not classified as corrupt merely
for being extra. Compare E0 watermarks and file metadata before/after;
withhold all marker output if observed change. This does not constitute a
cross-store atomic snapshot, raw verification of all E0, replay proof,
or completeness proof. Private identifiers, raw payloads and exception
details are not returned. No checkpoint/E0/trace writes, restarts or retries.
An OS/service owner still must independently obtain exact installed SHA,
service status, checkpoint and sanitized processor error; the draft does
not infer them. Any eventual live observation must preserve the existing
global gate and record both provenance and coverage verdicts separately.

## Dashboard AMOS plane: proposed source semantics

For Site #58's closed `Amos` model, AMOS owner proposes:
- `source_sha`: actual installed product SHA, never repo head/CI SHA;
  `observed_at_utc`: time of actual authorized local source observation.
- `service_state`: observed service status, not proof of progress.
- `source_state`: ready only with current positive source acceptance and
  coverage evidence; degraded for confirmed partial processing with otherwise
  healthy source; blocked for failed required gate; unknown if unobserved.
- `live_context`: verified only for a current authenticated Observer
  mission-bound context receipt with raw E0 provenance and source acceptance;
  not_verified for observed source without such a receipt; blocked if a
  required access/source gate is known to fail; unknown if not observed.
- `evidence_count` and `trace_count`: actual observed counts separately,
  not a completeness or truth predicate; null when unknown.
- `last_ingest_at_utc`: actual durable ingestion time, not GitHub source
  event time or processor heartbeat; null if unavailable.
- Entire AMOS plane null when installed identity/authorized read source
  is unavailable. Do not copy historical CI values into live telemetry.

Infrastructure #1030 owns approved publication; Site owns owner-only UI.
This is a proposal for coordination, not authorization or deployment.
Current historical failing readback must not masquerade as current telemetry.

## Independent Observer authorization boundary

A verified public marker is not a grant. Observer-01 needs its own
existing nonrevoked authenticated role/mandate, exact project/mission
UUID and revision, repo/issue scope and principal-bound read receipt.
Absent evidence: BLOCKED_NO_AUTHORIZED_OBSERVER_ROUTE. Never reuse
owner-only site session, external auditor grant, CI credentials or synthetic
fixture to claim R2 live qualification. Commander owns operational transition;
AMOS owns evidence and authorization receipts. #48 and Sentinel acceptance
remain independent. External #52 pilot is separate.

Next: exact-SHA fixture CI; owner-approved existing local read embedding
(if one exists), source diagnostics and exact marker receipt; then separate
Observer authorization verification. If absent, report the exact missing
authority/route, no grant or live mutation under this work order.


## Reassessment 2026-12-12 — current W2 recovery

Infrastructure run 48985848435 established stable E0/checkpoint [25218,25218],
25370 traces, successful AMOS intake and derivation, failed C02 intake.
Prior immutable envelope mismatch and source-owner read failure were not
reproduced. AMOS #58 fixed bounded source-pass capacity and stream isolation;
merged main 73782c0f0c3888cccbf7404a2c5e5cf564c341b1. Its controlled apply
run 48994699616 is in progress, not accepted yet.

Retain this diagnostic as a distinct product-side per-ID coverage and raw
marker verification candidate, not another envelope compiler replay or
a grant. Bound the observed E0 row and file counts; a limit withholds
the receipt, never establishes readiness. Check the opened trace identity
against the observed inventory and after reading. The prior global
aggregate gate is still not an individual coverage proof.

Next: qualify the refreshed fixture at exact head, then coordinate a
single bounded read-only source-owner invocation through the existing
Infrastructure #822 readback (no parallel collector, new route or raw E0
grant). Do not merge/apply this draft solely to eliminate an open PR.
The actual post-#58 source verdict and a reviewed embedding determine
the next action; Observer role/mandate and context/feedback integration
remain separate.
