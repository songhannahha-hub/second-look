# Reader evaluation

The [protocol](../eval_protocol.md) documents the frozen experiment and later clarifications. Exclusive matches raise a concern without establishing intent, effect size or bounds. Do not tune against held-out messages or labels.

1. Freeze reader, schema, policy, inputs and runtime. Use a separate run directory for every reader. The manifest records hashes. Each conversation is read once, then reused across four situations and three policies. The scorer checks input hashes, one reading per conversation and a complete reader × policy × scenario matrix. Missing and duplicate predictions stop scoring. A failed request must be recorded explicitly and receives no quantity credit, even when the reference quantity is missing. Test comparisons remain aggregate.
2. Score next action, quantity and delivery permission separately. Count wrong proposals among proposed plans, including wrong quantities even when action names match. Report all-four accuracy out of 26. Pair readers by conversation. For uncertainty, resample whole conversations together with all their scenarios. A scenario-level significance test would overstate precision.
3. Inspect only development failures. For example T08 changes a one-trip instruction. SQL keeps a stale restriction. A buyer might be asked again or a feasible order deferred. In T03 the wrong permission yields a different routing choice. Review the actual turns before inferring causes from fields. Of 19 development SQL action mismatches, five proposed a plan. Three passed the independent plan checks but chose a different route. Two used a forbidden warehouse. The gallery shows field differences and the specific plan check for each case.
4. Report errors in the denominator, including refusals, timeouts and budget blocks. A blocked batch cannot establish quality. The dashboard divides recorded spend by conversations with four correct actions. This proxy does not measure completed customer resolutions. Treat missing usage as unknown.
5. Before a stronger claim, commission unseen, independently authored threads. Have two bilingual reviewers label permission, supersession, action and evidence independently. Adjudicate disagreements before freezing. Include corrections, invoice-only language, distinct orders and contractual conflict. Keep that study separate.

## Claude 5.5 campaign

[Saved results and verification instructions](../reports/claude-v1/README.md) cover the completed run. No further paid runs are authorized.

The [one-time workflow](../.github/workflows/claude.yml) runs on the current main revision. The fixed order is Haiku, Sonnet and Opus. Each reader gets 24 development and 26 test conversations, in that order. No smoke generations, tuning between models, automatic retries or replacement models. Every reader gets the same frozen prompt, JSON schema, medium effort, standard global inference, 2,200 output tokens including reasoning and 60-second SDK timeout.

Prices come from the [Anthropic model catalog, pinned revision](https://github.com/anthropics/skills/blob/c82f95bc9d46711013adb11f692bcd915f559ce0/skills/claude-api/shared/models.md). Values are USD per million tokens for ordinary text. No tools, caching or fast mode are requested. The workflow verifies active model IDs, output limits, structured outputs and medium effort using the Models API before generation.

| API model | Input | Output | Maximum allocated for 50 readings |
|---|---:|---:|---:|
| claude-haiku-5-5 | $0.10 | $0.50 | $0.1225 |
| claude-sonnet-5-5 | $2 | $10 | $2.45 |
| claude-opus-5-5 | $4 | $20 | $4.90 |

All 150 allocations together total **$7.4725** of the $8 authorization. Each reserves 13,500 input tokens. Both the UTF-8 byte count including schema and the provider token count must fit within 5,308, leaving 8,192 for overhead. The SQLite ledger reserves the full amount before each generation. Successful calls record returned token usage, rounded up to microdollars for the ledger. No released funds are reused. Unknown usage retains its allocation. The provider invoice is separate from usage estimated at catalog rates.

Only the live step receives the repository secret. A permanent tag named `claude-eval-v1-claimed` is created atomically before that step. This prevents a duplicate dispatch or another runner from starting with an empty ledger. Never delete the tag or retry a run. On an interruption, reconcile the provider's usage first. Any new campaign requires separate authorization and a new budget review. The ordinary offline test suite uses a mock transport, including for the full six-batch rehearsal.

The scorer runs separately without credentials. Each completed partition publishes only its manifest and aggregate scores. The summary tracks served responses, attempts, reservations and unresolved usage. A budget stop preserves completed partitions. An interrupted partition with usable responses gets a separate lower-bound report with no credit for the remaining conversations. It stays out of the main comparison. The ephemeral runner discards raw responses, predictions and request IDs. Saved aggregates can be checked against manifests and arithmetic, but independent rescoring would need the original private predictions or a separately approved new experiment.
