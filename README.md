# aimeton-memory-os

[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

Evidence-governed, four-axis memory core and context compiler for the AIMETON Cognitive Operations Complex (AIMETON.COGOPS).

## Scope

This repository implements the bounded AMOS MVP core:

- immutable evidence and descriptor-first access;
- policy-aware ContextBundle compilation;
- four projections: scope/purpose (V), role/authority (R), ontology/state (O), and evidence/associations (A);
- deterministic compatibility checks before operational context admission;
- governed writes, verifiable actions, and replayable traces.

It is not a general RAG framework, a full fractal runtime, a graph database, or an autonomous agent executor.

## MVP boundary

The first vertical slice proves:

raw evidence → projections → compatibility checks → ContextBundle → permitted action → deterministic verification → trace and recovery.

OpenRAG is an optional document/retrieval edge. It is not the source of truth, policy engine, or final ContextBundle builder.

## MVP-0 Continuity Kernel

Version 0.1.0 introduces the first executable AMOS vertical slice for cognitive continuity:

- canonical mission state and immutable evidence references;
- deterministic CR-01…CR-06 evaluation;
- derived ContextBundle compilation;
- duplicate-mutation prevention;
- source-version/snapshot drift blocking;
- fresh-process recovery without raw chat history.

The canonical fixture is deliberately small and uses a real AIMETON repository-identity drift incident. Passing it proves only the bounded continuity mechanism; it does not prove the broader AMOS hypothesis or F1 effectiveness.

## MVP-1 Shadow Living Development Corpus

Version 0.2.0 adds the first Life-and-Activity Learning execution path over a real AIMETON GitHub lifecycle:

- source-grounded GitHub lifecycle receipts are wrapped as immutable E0 Evidence Envelopes;
- the append-only log refuses destructive replacement under an existing evidence ID;
- bounded E1 observations, E2 claims, E3 decisions and E4 derived knowledge preserve provenance;
- the same evidence is projected into V/R/O/A and evaluated through CR-01…CR-06;
- the resulting ContextBundle is explicitly `SHADOW` and forbids GitHub/production mutation;
- event-sourced replay distinguishes historical `open` state from later `closed` state without rewriting earlier evidence;
- the trace records snapshot identity, evidence digests and CR reason codes.

The first real fixture is the lifecycle of Issue #6, whose accepted P0 decision was followed by a GitHub `closed` event. This is development/dogfooding evidence, not an unseen F1 benchmark.

## MVP-2 Read-only Shadow Collector

Version 0.3.0 adds resumable continuous intake for selected AIMETON GitHub repositories:

- authenticated GET-only GitHub REST reader with no mutation methods;
- durable SQLite E0 storage with append-only evidence IDs and digest collision checks;
- independent resumable cursors for issue events and issue comments;
- restart/idempotency: already ingested source objects are not duplicated;
- ingestion-time partition tagging: `development`, `holdout_candidate`, or `frozen_holdout`;
- no paid LLM dependency and no dedicated AMOS compute requirement.

This collector remains Shadow-only. Scheduling and persistent placement must follow AIMETON infrastructure contracts rather than repository-local ad hoc deployment.

## MVP-2 Post-persistence Shadow Processing

Version 0.4.0 completes the processing half of the continuous Shadow path:

- the processor opens the durable E0 SQLite store in read-only mode;
- every persisted evidence record gets a deterministic E1 observation, bounded V/R/O/A projection, CR-01…CR-06 evaluation and immutable Shadow trace;
- source comments may create E2 source-assertion candidates, never truth by frequency or similarity;
- source-grounded decision patterns can create E3 decisions and E4 derived knowledge only with preserved E0 lineage;
- trace files are immutable/idempotent: a replay either matches byte-for-byte or fails closed;
- processor runs never change E0 evidence count and perform no GitHub/provider mutations.

The initial live decision-lineage target is the already persisted Issue #6 acceptance comment followed by its closed event. The post-start Issue #20 marker is the live per-evidence trace acceptance target.

## MVP-3 Multi-repository Shadow replication candidate

Version 0.5.1 corrects the least-privilege second-source contract for active private AIMETON application repositories:

- the accepted public AMOS source keeps `issue_events_plus_comments`;
- repositories with a verified complete Issues view may use `versioned_pull_snapshots_plus_comments`;
- `AIMETON/Choke_ring_antenna` uses `versioned_pull_snapshots` because its runtime credential has a complete PR view but only a partial Issues-comment view; each pull-request state version is persisted as a distinct immutable E0 snapshot keyed by source object and `updated_at`;
- repositories keep independent durable stream cursors in the same SQLite store;
- post-persistence processing reuses the same E1-E4, V/R/O/A and CR-01…CR-06 semantics;
- pull snapshots preserve repository scope, pull/issue number and observed source state in the immutable Shadow trace.

The first replication target is private `AIMETON/Choke_ring_antenna`. Diagnostic run `41085827899` proved the runtime credential sees all 67 pull requests but only 2 of 52 repository issue comments, so issue comments are excluded from this source contract rather than silently treated as complete. This code remains a live-acceptance candidate until the corrected runtime is deployed and a post-start PR state is replayed exactly once.

## MVP-4 Provenance-governed C02 activity (bounded acceptance)

As of 2026-11-01, the live AMOS Shadow collector uses `activity_stream` for
`AIMETON/Choke_ring_antenna`: PR snapshots, complete Issues comments,
Issues events and versioned Actions workflow runs. The existing token now has
Issues read permission. The historical PR-only limitation documented above
is **superseded in runtime**, not a current source-coverage contract.

The C02 Command Router now records an exact downstream run ID returned by
GitHub workflow dispatch in a GitHub Actions bot-authored receipt. AMOS validates
FOUR immutable E0 sources (owner command, bot receipt, router run, downstream
run), SHA-256 of the command, source identity and workflow identity before
claiming a verified **dispatch** link. It does not equate dispatch success with
successful execution or a scientific admission.

The post-persistence processor emits an immutable
`amos.live-dispatch-provenance` trace from terminal run versions without
extra network calls. An independently replayed live example proved
`causal_status=VERIFIED` while retaining a downstream `failure`:
[full acceptance record](docs/evidence/MVP4_C02_DISPATCH_PROVENANCE_ACCEPTANCE_2026-11-01.md).
Historical C02 events without a trustworthy exact link remain UNRESOLVED.
Mission-state reconstruction and incremental affected-event processing remain
open [in Issue #36](https://github.com/AIMETON/aimeton-memory-os/issues/36).

### W2 source recovery — 2026-12-12

Live Infrastructure run [48985848435/job150669007496](https://github.com/AIMETON/aimeton-infrastructure/actions/runs/48985848435/job/150669007496):
installed AMOS e1f4e424, E0 and checkpoint [25218,25218], 25370 traces.
AMOS intake and derivation succeeded, C02 intake exited 1. Independent
connected GitHub view returns a C02 issue event at offset 2001 and 14006
workflow runs (offset 14001 also accessible). The installed collector
always stops after 20 pages of 100 objects even when the committed cursor
already covers the old history. This definite capacity defect is a strong
candidate for the remaining C02 failure; its actual terminal exception
under the service credential has not yet been established.

Candidate repair: separate bounded source-pass budgets (pull snapshots 32,
comments 32, events 64, workflow runs 192 pages) sized for observed corpus
rather than the old universal 20. Continue other independent streams after
a source error; never advance the failed stream's cursor on incomplete
pagination, retain immutable partial E0 for idempotent retry, preserve
nonzero CLI exit and fixed failure categories (20 pagination; 21 HTTP
401/403/404, not proof of missing permissions; 22 other HTTP; 23
transport; 24 source contract; 25 immutable ID collision; 26 mixed).
SQLite failures still propagate. No scope/credential changes and no
weakening source or trace acceptance.

This is a bounded recovery profile, not a scalable final ingestion strategy
or proof of cross-page snapshot consistency. Full-history polling can
consume hundreds of GETs per cycle; measure request count/time/rate limit
after a qualified release and replace repeated full scans with governed
incremental/windowed reconciliation and existing signed event ingress
(#30, #36). Do not increase bounds blindly, silently advance incomplete
cursors or infer complete history from GitHub total_count alone.
Fixture CI verifies >2000 events and >14000 runs, partial pass recovery
without duplicate E0, and continued independent streams. Actual deployment
and server receipt remain separate.

### W2 interrupted HTTP response recovery — 2026-12-12

Infrastructure [49005605574/job150732348956](https://github.com/AIMETON/aimeton-infrastructure/actions/runs/49005605574/job/150732348956) at 17:44:40 UTC observed the exact installed #58 CLI blob and a current-unit C02 intake exception hint `http_incomplete_read` in the preceding-stage-bounded journal window. AMOS intake and derivation succeeded; 26858 stored E0 matched their envelope traces individually (zero missing/invalid/filename collisions). The transport interruption is observed; the upstream cause is not independently established.

The GET-only client retries the identical page after `IncompleteRead`, `RemoteDisconnected`, connection reset or timeout, discarding the partial body. At most three attempts per page and six additional attempts per client/collection, with short bounded backoff. HTTP 401/403/404 and other HTTP status failures are not retried. Exhausted/nonretryable HTTP protocol exceptions are classified as transport failure (exit 23), the incomplete stream's cursor remains unchanged and independent streams continue. The CLI reports a sanitized retry count. No credential, source scope, E0 history, trace or acceptance policy change.

Tests inject interrupted reads before JSON parsing, successful same-page retry, repeated failure after a previously durable page, independent stream progress, total retry cap and no HTTP denial retry. This is a bounded recovery change, not a proof of live source completeness, upstream reliability or a scalable substitute for incremental reconciliation.

### W2 source representation identity — 2026-12-12

Infrastructure 49007264033/job150737687310 observed C02 stream reports:
issue events and workflow runs incomplete with immutable-evidence collision
(exit 25); pull snapshots and comments complete; five transport retries.
The exact differing fields were not observed in the sanitized report.

Separate the historical source object/version assertion from later raw
representations. In the two affected C02 development streams only, preserve
a different payload in the existing E0 store as a digest-addressed
`github.source_representation_variant`, with original ID/digest, full raw
representation, source-reported timestamp and explicit host-wall acquisition
clock. Never modify previous E0, IDs, derived trace bytes, or causal authority.
The existing strict append invariant remains. The new type is not an event
or workflow result; context labels it representation-only.

Only the explicitly enumerated nested issue context fields, actor profile
fields and repository description/profile metadata may be treated as
nested-context-only when every other field and original envelope identity
match. This is a conservative representation policy, not proof of the actual
historical difference. Changes in status, conclusion, identity or unknown
fields remain unresolved. Preserve them and continue collecting independent
observations, but hold the stream cursor and nonzero acceptance even if
the conflicting source response later disappears. No automatic adjudication
or overwrite. Future explicit owner resolution is required for such conflicts.
No new database or ACL, source scope, network retry budget or paid calls.

Tests verify old evidence and trace bytes, distinct representations, replay,
context marking, unresolved conflict persistence, and later-item collection.
Live exact-source acceptance remains separate; incremental reconciliation
is still needed under #30/#36.

## G3/G4 External Audit Gateway — bounded pilot

As of 2026-11-01, synthetic-only G3 staging is available at
[aimeton.ru/audit-demo](https://aimeton.ru/audit-demo/), with a fixed G1
synthetic package and G2 one-time/continuing grant engine. The web route is
separate from production AMOS E0 and private project data.

The existing AIMETON site administrator can manage synthetic audit grants at
`/admin/audit` using the existing authenticated session and CSRF gate.
[Site PR #47](https://github.com/AIMETON/aimeton-site/pull/47) was deployed
under exact SHA `5e970cc3b1754abfe9991f7568e70fa04ff4a151`.
Independent isolated server acceptance
[infra run #41306260445](https://github.com/AIMETON/aimeton-infrastructure/actions/runs/41306260445)
passed: login/session, CSRF, grant issue/list/revoke, 1-of-12 concurrent
one-time redemption, continuing redemption and no raw token in audit logs.
The smoke uses throwaway SQLite databases, not production admin or AMOS E0.

G4 real-project work is currently **not an authorized public release**:
- [PR #48](https://github.com/AIMETON/aimeton-memory-os/pull/48)
  adds a deterministic, digest-bound curated public-source package compiler
  and a separate QUARANTINED external findings store.
- [PR #49](https://github.com/AIMETON/aimeton-memory-os/pull/49)
  adds the source-pinned, six-record
  `tests/fixtures/g4_first_public_project_candidate.json` for the
  publicly documented `AIMETON/aimeton-memory-os` project. Explicit
  `publication_authorized=false`; no private E0 material is included.
- [PR #50](https://github.com/AIMETON/aimeton-memory-os/pull/50)
  binds quarantined external findings to the exact snapshot and known
  `PUB-NNN` reference, with negative tests for forged manifests,
  unknown project items and unapproved evidence URLs.

**Authority boundary:** digest equality and public GitHub visibility do
not constitute authenticated owner release approval. Real-project audit
links and an external model review remain blocked pending exact-snapshot
owner consent, identity/audience policy and independent external reviewer
admission. External findings must never automatically update E0, E3/E4 or
cause engineering operations. Current G3 remains synthetic only.

## Research: governed external knowledge admission

[TrojanPony — memory admission and affected lineage](docs/architecture/TROJANPONY_GOVERNED_MEMORY_ADMISSION_RESEARCH_2026-12-02.md) captures candidate revocation semantics, perception/assumptions/validity scope and synthetic negative tests; research only, no runtime or policy change.

## Repository layout

- docs/architecture — contracts and architecture decisions
- schemas — machine-readable contracts
- src/aimeton_memory_os — implementation package
- tests — golden fixtures and deterministic validation
- scripts — local, dependency-controlled validation tools

## Automation and runner placement

AMOS follows the AIMETON runner-placement standard instead of owning a dedicated compute server.

- baseline governance, schema validation and deterministic unit tests are `PERSISTENT_CONTROL` workloads;
- the canonical repository-scoped runner identity is `aimeton-memory-os-ci` with label `memory-os-ci` on the persistent AIMETON main-server control plane;
- CI must use self-hosted AIMETON capacity and must not depend on GitHub-hosted runners or Marketplace Actions;
- heavy corpus replay, ablation, benchmark and large-regression workloads are future `SHARED_BURST` candidates and must not be silently moved onto the persistent control lane;
- shared-burst activation requires separate infrastructure placement and live acceptance before dispatch is enabled.

The baseline workflow materializes an exact commit SHA with Git directly, requires Python 3.12+, validates repository contracts and executes dependency-free tests.

## Status

**MVP-3 multi-source Shadow collection ACCEPTED; MVP-4 exact C02
command-to-dispatch provenance and immutable trace ACCEPTED as a bounded
vertical slice.** The live server uses the five-minute polling timer, durable
append-only E0 and source-independent cursors; run-specific immutable evidence
is independently verified. Neither full engineering mission recovery,
performance/ablation gates nor authenticated webhook delivery has yet passed
acceptance. Verified routing is not proof that downstream work succeeded.
Architectural effectiveness remains a hypothesis pending frozen-holdout evals.

## License and trademarks

Apache-2.0. See LICENSE and NOTICE. AIMETON names and marks are governed separately by TRADEMARKS.md.

SPDX-License-Identifier: Apache-2.0

## Shadow idle-cycle efficiency (candidate)

The Shadow processor uses an **append-only E0 watermark checkpoint** in the traces directory
(`.shadow-processor-checkpoint.json`). When the E0 row count, max rowid and trace
file count have not changed, the normal cycle performs only constant-size SQLite
metadata reads plus a trace-file count; it skips JSON parsing, ContextBundle
compilation and existing-trace replay. A new E0 receipt, a missing trace or
a missing/invalid checkpoint forces deterministic reconstruction. The checkpoint
is written atomically only after trace processing succeeds; it is not a source
of truth. Run `python3 scripts/compile_live_shadow.py --db ... --output-dir ... --verify-all`
for an explicit full integrity replay (the normal idle fast path does not validate
each existing trace byte-for-byte). Running with `--verify-all` also detects
immutable collision/tampering in existing traces.

This is **compute optimisation**, not webhook delivery: the currently deployed
five-minute GitHub polling timer continues until an independently
verified event receiver, authenticated delivery, durable queue and reconciliation
fallback are available. Do not reduce intake frequency before that deployment.

## Continuity research references

[Claude Code guide / AIMETON–AMOS assessment](docs/architecture/CLAUDE_CODE_GUIDE_CONTINUITY_RESEARCH_2026-11-23.md) maps source-pinned harness, interruption/recovery and memory-evaluation patterns to existing CCC, Mission Context v1 and Issues #36/#53. Research only; no runtime admission or changes to AMOS scope, compatibility gates or preregistered ablation.

[Figure The Loop — collective learning research](docs/architecture/FIGURE_THE_LOOP_COLLECTIVE_LEARNING_RESEARCH_2026-12-23.md) reserves evidence-governed experience sharing, applicability-scoped reuse, independent held-out comparison and revocation as a deferred research candidate. No runtime, schema, policy or budget change.

[Organon and evidence-governed use of memory](docs/architecture/ORGANON_MEMORY_REUSE_RESEARCH_2026-12-26.md) proposes tests for continuity, competing explanations, practical verification and transfer across tasks. Research only, with no change to admission or execution. See [implementation task #70](https://github.com/AIMETON/aimeton-memory-os/issues/70) for dependencies and offline acceptance criteria.

### Semantic collapse research (planned)

[Semantic collapse detection and memory safeguards](docs/architecture/SEMANTIC_COLLAPSE_RESEARCH.md) extends Life-and-Activity Learning with provenance-aware diagnostics and bounded evaluation. Status: research candidate; no new runtime capability, provider call, or memory promotion authority.
