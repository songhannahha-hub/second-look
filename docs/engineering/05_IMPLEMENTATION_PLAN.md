# Implementation sequence

Keep 70a1ab4 recoverable. This branch adds audit material only. Proposed work starts under a new schema and feature flag. Preserve the original CLI, reader comparisons, examples and recorded results.

| Order | Work and dependencies | Exit evidence |
|---|---|---|
| 1 · Contain P0 | Block approval on unresolved product, ambiguous changes, questions presented as grants, conditional instructions or conflicting terms. Require review for uncertain cancellation. Isolate role and draft per case, reject late refreshes. No model dependency. | F01–03, F06–10 and A04–05 cannot generate unsupported commitments. F14 passes across tabs, mobile, retry and failed writes. F18–20 remain green. |
| 2 · Capture history | Introduce verified identity, append-only message IDs, expected revisions, draft storage and tenant-scoped search. Backfill examples in a separate store. Normalize search only. | F15–16 pass for new, updated and restored cases. No tenant leakage. Duplicate and out-of-order writes tested. |
| 3 · Interpret and replay | Add typed proposals, question links, grouped numbers, locale-aware dates, quantities, deltas, conditions, simulation and support intent. Require merchant definitions for pack versus item and signed revision authority. | F02, F06–13 and A01–05 match semantics. Replay is deterministic. Simulation leaves the operative revision and approvals unchanged. |
| 4 · Resolve and allocate | Obtain SKU aliases, color and size mappings, bundles, inventory versions and dispatch terms. Add requested lines, then joint allocation and atomic approval. | F01, F03, F10 preserve every line. No unsupported substitution, oversell, partial commit or stale hold under races. |
| 5 · Answer and clarify | Add scoped retrieval for price, fees, cutoff, refunds and prior orders. Introduce merchant Q&A and separate buyer drafts with citations. Start with explicit unknowns. | F04–05, F11 and F17 reviewed in Vietnamese. Missing data prompts a precise question. Zero invented amounts or guarantees. |
| 6 · Evaluate optional AI | After data consent, independent labels, spend authorization and safety gates, compare versioned structured readers in shadow mode. | Publish paired aggregate results with costs and errors. Require operator signoff before any customer-facing pilot. |

## Release and rollback

Use additive tables. Snapshot and restore-test before migration. Replay old single-card histories into a separate projection with historical assumptions labeled. Compare old and new decisions offline, then shadow without side effects. Keep approval namespaces versioned. On disagreement, fail closed and require review. Disable the new path on cross-case text, invalid consent, stale approval, double reservation or unverifiable promises. Preserve new events for reconciliation and keep unsupported multi-line cases read-only on rollback. Never reuse old approval tokens or dual-write external reservations.

Product scope in docs/PILOT.md originally excluded custom mixes and price. Confirm which merchants sell individual sets, who can authorize substitutions, when fees expire, which time zone and cutoff apply, and how returns are handled before enabling those capabilities. Missing answers need explicit unknown states.
