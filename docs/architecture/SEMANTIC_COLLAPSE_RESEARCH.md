# Semantic collapse — evidence-governed memory research

Status: planned research candidate, 2026-12-26. No implemented detector or verified mitigation claimed.

## Source and applicability

[Kong et al., Nature Machine Intelligence (2026)](https://doi.org/10.1038/s42256-026-01345-2), [preprint](https://arxiv.org/abs/2605.17193): interacting LLMs in closed-loop simulations can converge semantically during inference despite lexical variation. Thirteen tested interventions did not reliably restore coherent diversity. The study does not demonstrate that every goal-oriented convergence is pathological or that any proposed grounding intervention universally works.

AMOS already distinguishes E0 primary evidence, E1 observations, E2 claims, E3 decisions and E4 derived knowledge in [Life-and-Activity Learning](LIFE_AND_ACTIVITY_LEARNING.md). Reuse those boundaries, the [semantic relation research baseline](SEMANTIC_RELATION_LAYER_RESEARCH_BASELINE.md) and existing replay/compatibility/ablation controls. No extra storage tier, runtime service, model training or authority is implied.

## Planned stages

1. **SC-0 / baseline:** offline replay of authorized sanitized existing agent traces (first candidate: Claude Code) and public/synthetic fixtures. For each window preserve task phase, claim/evidence lineage, source identifier/digest, freshness, versions and verified outcome. Compare shared-source paraphrases, unrelated lexical novelty, stale/contradicted evidence and normal convergence on a verified solution. Separate development from frozen holdout and independent replication; preregister metrics and thresholds after exploratory calibration.
2. **SC-1 / shadow diagnostics and memory safeguards:** estimate semantic similarity/novelty, derivative-claim repetition, independent-source coverage, unresolved contradictions and verified progress. Similarity is probabilistic advisory metadata, never truth or a reason to delete rare hypotheses. Preserve E0 and lineage, distinguish independent corroboration from repeated derivations, avoid confidence inflation by counting paraphrases, and make relevant counterevidence and uncertainty retrievable. Missing observations or denied access remain unknown. ContextBundle derivations must remain reproducible and policy-scoped.
3. **SC-2 / evaluate prevention:** compare baseline retrieval and provenance-aware retrieval plus fresh authorized external evidence, counterevidence and task-conditioned alternatives under matched tasks and budgets. Measure verified useful progress, false positive/negative rates, unsupported promotions, contradiction retention, evidence recall, latency and resource overhead. Novelty without usefulness is not improvement. Validate on frozen holdout and independent reproducer; require no material safety/quality/performance regression and appropriate admission review before promotion.

## Boundaries

Respect existing access, data minimization, redaction, retention, deterministic compatibility and replay contracts; do not export private traces, prompts, credentials or sensitive memory. No inference or external data retrieval merely because a timer fired or a similarity score changed. The memory layer supplies lineage and advisory diagnostics; mission control and evidence verification remain separate. Existing F1 entry gates and validation baselines are not changed. No dates, thresholds or resource commitments are asserted before calibration.

Next safe implementation step when admitted: define a versioned offline fixture manifest and run a dependency-minimal replay without paid inference, then review the results before any schema change.
