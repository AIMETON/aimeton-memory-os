# P2 envelope batching

Refs #36, #53. Base 034ad23f35b57529b097e75f6431284d8241d16e. Offline only. Use shadow_batch.advance(source, index, recipe="v1", limit=128) on an isolated append-only collector copy. Protect the index like E0. Each generation binds the absolute source and recipe. Start a fresh index after restore, compaction, recipe change or mismatch. Keep the prior file for rollback. Never serve partial results to agents.

The cursor and envelope bundles commit together. The identity prefix scan is linear and assumes immutable metadata and payloads. Only new payload parsing and compilation are bounded. Compare against full replay before promotion. No production switch, decision-chain or dispatch acceleration yet. Next integrate dependency_index for affected chains.

Local 11 tests passed including late events, full envelope equivalence, unchanged E0 bytes, missing prefix, advanced cursor, recipe mismatch and failed batch rollback.
