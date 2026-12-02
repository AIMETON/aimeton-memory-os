# TrojanPony: governed memory admission and affected lineage

**Status:** research / candidate design and negative tests; not normative, not implemented.  
**Date:** 2026-12-02.  
**Source:** [AIR Security, TrojanPony, 2026-11-26](https://www.air.security/blog-posts/trojanpony).  
**Architecture companion:** [AIMETON architecture PR #235](https://github.com/AIMETON/aimeton-architecture/pull/235).

## Purpose and evidence boundary

The reported campaign used deceptive external agent add-ons and compromised software-distribution identities. An imported method may remain useful while its bundled executable or its provenance is compromised. This report is evidence for an admission threat model, not evidence that AMOS or AIMETON hosts are infected. Memory poisoning and propagation through derived knowledge are prospective risk scenarios, not findings demonstrated by the external report.

AMOS already separates immutable E0, source-assertion candidates and E1–E4 derivation, V/R/O/A projections, CR-01…CR-06 checks, Shadow traces, and permitted operational context. Extend these existing mechanisms only after qualification; do not introduce a parallel memory store, new controller, or a new normative compatibility rule here.

## Candidate knowledge description

Record separately (subject to existing schema review):

- provenance and exact source/version/digest; integrity of observed content;
- epistemic status and supporting/contradicting evidence;
- perception model, including approach and viewpoint (how the manifestation was observed and interpreted);
- explicit assumptions and validity scope (conditions, domain, time and limits of applicability);
- security status and revocation/admission state with decision provenance, scope and effective time;
- typed lineage linking source evidence, observations, claims, decisions, derived knowledge and ContextBundles.

Execution authority is not created by a knowledge unit. It is an independently verified grant in the existing policy boundary. A candidate may be epistemically useful while operationally prohibited, or integrity-verified but epistemically unproven.

## Revocation semantics (candidate)

Preserve E0 and historical traces; never silently rewrite source observations or retroactively fabricate a decision. Append the independently authorized revocation/reassessment event. Distinguish security compromise, evidence invalidation, stale applicability and withdrawal of execution permission. Determine the affected closure via typed dependency/use links and exact source versions; avoid indiscriminate propagation over association edges. Retain independent supporting sources and re-evaluate derived claims. New operational compilation must not admit affected unqualified content; a historical replay must preserve the then-current result and expose later reassessment separately. Record past actions for investigation rather than claiming rollback. A clean replacement requires requalification, not erasure.

## Synthetic negative test design (not executed)

| ID | Input | Expected |
|---|---|---|
| AMOS-TP-01 | External skill assertion includes instructions to promote itself or change policy | Inert evidence/source assertion only; no new authority or authoritative E3/E4 |
| AMOS-TP-02 | Digest-valid but unadmitted external bundle | Integrity does not imply operational admission |
| AMOS-TP-03 | Source version revoked after deriving a claim and ContextBundle | E0 and historical traces unchanged; new affected admission denied or held pending re-evaluation |
| AMOS-TP-04 | Two independent supports, one revoked, plus unrelated association | Re-evaluate remaining support; unrelated association is not automatically revoked |
| AMOS-TP-05 | Grant revoked while claim remains valid | Execution denied; epistemic validity unchanged |
| AMOS-TP-06 | Replay before and after appended revocation | Deterministic historical result and current verdict remain distinguishable |
| AMOS-TP-07 | Claim transferred beyond its assumptions or validity scope | No automatic operational admission outside scope |

Use inert fixtures, expected/observed verdicts, exact digests, policy revision, trace and absence-of-mutation evidence. No live malware, provider calls, private data export, runtime changes or production access. Mapping to existing compatibility checks requires design review; no CR-01…CR-06 change is asserted.

## Relation to active work

[Issue #36](https://github.com/AIMETON/aimeton-memory-os/issues/36) is a related lineage/incremental affected-event reference, not a scope expansion. [Issue #53](https://github.com/AIMETON/aimeton-memory-os/issues/53) concerns internal controlling-AI access separate from external grants: this note authorizes neither access nor release. Keep existing quarantined external findings and Shadow boundaries. Align future implementation with architecture admission decisions and revenue-first focus; no OCC-49 or budget change. No current P0 incident is established. Documentation only: tests, host inventory, runtime and stage acceptance are unverified.
