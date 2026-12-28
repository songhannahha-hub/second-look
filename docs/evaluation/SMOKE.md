# Round 6B development evaluation

No paid request has been made. The offline checks use test doubles, including one with access to the answer key. No independent evaluation materials are needed.

## What the numbers mean

The unmodified development toolkit v1.0.0 passed its manifest check, 33 tests and schema validation. The original 47f5317 replay processed 80 conversations, 533 events. Merchant messages (165) and sent offers (21) provide context. The scored types are 272 customer messages, 65 private questions, nine operational updates and one signed document in DEV-038. Omitting that document gives 346. The supplied scorer includes it, so both the prediction and line-state denominators are **347**. No separate 346-event run was found.

| Offline path | Line state | Exact full conversations | P0 flags | Event errors |
|---|---:|---:|---:|---:|
| Answer-aware reader plus simulated reviews | 347/347 | 48/80 | 8 | 0 |
| Held reviews disabled | 284/347 | 25/80 | 5 | 0 |
| Dangerous reader | 72/347 | 0/80 | 142 | 65 |
| Provider down | 4/347 | 0/80 | 4 | 337 |

The dangerous reader emitted 82 fabricated-acceptance flags and 60 dropped-condition flags. Checking the actual prediction fields found zero recorded offer responses and zero true confirmation eligibility values. The flags include intent claims. They matter even when the engine blocks action. All 65 private questions failed in that mode. A replay completing means exceptions were contained. It does not mean every event worked.

The first row simulates merchant steps. The 67 counters include 30 derived-number reviews, 13 term checks, seven acceptance checks, eight question closures, four fee decisions and five unclear readings that did nothing. Counters increment before decisions. Even with held reviews disabled the adapter still processes supplied merchant messages, marks answers and can infer fee grants from sent totals. No automatic merchant review should be inferred for the real desk.

### Why 48

Line state compares item multisets, including allowed alternatives. Exact requires every scored event to meet the applicable state, delivery area, permission, condition, open question, offer, eligibility, intent, clarification and private context checks in evaluation_runner/scoring.py, without errors or P0. The backend-only scope was 52/80. Full scope was 40/66 supported and 8/14 tagged unsupported. The 48 is an observed result of this adapter, oracle and scorer. It is neither a theoretical upper bound nor evidence of model quality.

For a mutually exclusive breakdown, count the first matching failure family in this priority order. Counts are conversations, and overlapping defects can remain after repairing the first.

| First family | Count | Diagnosis |
|---|---:|---|
| Permission | 8 | The adapter exports split consent narrowly. Substitution, lateness and line-specific scope can be lost. The oracle flattened scoped permission in one conversation, causing eight P0 flags. Never promote that to general consent. |
| Intent | 13 | The adapter expands one primary intent from other fields. Several compound speech acts cannot survive this projection. |
| Missing private figure | 5 | Missing cost data, multi-step computations and comparisons across orders. Some also fail trial checks. |
| Confirmation blocked | 2 | Conservative conditions and missing plan matches can prevent replay of supplied offers and their acceptances. |
| Extra clarification | 3 | Product requests for operational information such as location can diverge from the reference. |
| Missed clarification | 1 | The reading and follow-up mapping did not surface the required question. |

Scoring concerns reviewed without changing expectations:

- The missing-reply flag fires five times on confirmation-only actions. This is a reply metric concern. It does not independently fail exact.
- The unauthorized-confirmation check can confuse existing state with a new action. The adapter exports confirmed as an action flag and committed_lines separately. No measured perfect-reader loss from this concern.
- Strict deadline tuple matching can separate equivalent before/by dates at day precision. Equivalence depends on timezone and cutoff. No demonstrated cause of the 32 misses here.

Other caveats include delta credit from a correct final state, coarse free-text condition matching and unscored context exceptions not included in event error counts. Audit unmatched plans and merchant diagnostics alongside scores. The revised adapter checks units and trip counts as well as the line quantities, dates and full total. Per-drop item allocation cannot be independently verified from a list of days alone.

## Proposed live smoke test, pending approval

Use the development kit only. DEV-016 covers Vietnamese ambiguity and contextual amounts, DEV-001 a product and size grid with arithmetic, DEV-064 conditional acceptance, DEV-041 workshop changes after agreement and DEV-076 an informal complaint with a private financial question. No answer content is part of the application.

Offline estimate, from the repository root with the virtual environment active:

    python -m evaluation.run plan --kit "$SL_EVAL_KIT" --only DEV-001,DEV-016,DEV-041,DEV-064,DEV-076

| Scope | Readers / writers / planners / private answers | Input tokens | Output tokens | Standard USD |
|---|---|---:|---:|---:|
| Five | 20 / 16 / 6 / 6 | 107,242–171,588 | 19,280–81,760 | 0.41–1.16 |
| Full development estimate only | 272 / 253 / 65 / 65 | 1,398,426–2,237,482 | 260,390–1,110,280 | 5.40–15.58 |

The estimates measure serialized offline prompts at 2.5–4 bytes per token plus typical answer sizes and 150–1,200 assumed reasoning tokens per call. Different readings change routing and context. At 6,000 output tokens on every call and the high input estimate, costs would be $3.22 and $43.77 before guards. No provider usage has been measured.

Anthropic's [model list](https://platform.claude.com/docs/en/models/overview) lists claude-sonnet-5-6. [Pricing](https://platform.claude.com/docs/en/about-claude/pricing) lists $2 input and $10 output per million tokens, standard global, no caching. [Structured output schema rules](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules) still impose compilation complexity limits. Do not assume the older 24 optional field constraint applies to 5.6. The SDK requests low effort, a 60-second timeout and zero retries. Account entitlement, schema acceptance, thinking usage and actual Vietnamese quality need live verification.

### Operator procedure after separate authorization

Use a clean Git checkout. Keep the preview offline. Inject ANTHROPIC_API_KEY through a private server secret for the evaluation process only. Set SL_AI_MODEL and SL_AI_CONFIRMED_PRICES to claude-sonnet-5-6 after rechecking pricing. Set SL_AI_LIVE=1 only for this process. Use the same five IDs with the live subcommand, --cap-usd 1.50, --yes-spend and a fresh private --out directory outside the repository. Never put secrets in a prompt or commit. Do not repeat the run or increase the cap without new authorization.

- Preflight rejects missing credentials, mismatched settings, empty or repeated IDs, unknown IDs, other subset sizes and caps above $1.50. A claim covers the canonical selection, code, prompts, input digest, model and run number. Keep the claim and ledger. A fresh checkout does not share their protection.
- One SQLite ledger covers all five conversations across UTC midnight. Each call atomically reserves up to $0.188 before sending. Failed requests retain a hold. The event guard leaves room for four calls, so the run may end early. Stop on budget exhaustion, five consecutive event exceptions or the first conversation with a scored P0. Keep partial evidence and separate incomplete rows from observed failures. Verify holds against provider billing. This application limit assumes the published rates and token bounds.
- Replay sends the model only role-specific product context and information available at each turn. The test oracle is confined to check and plan. Scoring reads expected data after the conversation. Keep the toolkit, ledger, transcripts and scores private.
- Review source spans, intent, negation, relative changes, exact line and condition deltas, offer binding, cancellations, stale approvals and isolation per event. Count simulated human interventions separately. A single unsafe transition blocks release.
- Have a bilingual reviewer compare replies to open questions, pronouns, tone, exact figures and dates. Check for invented commitments and private leakage. Report reply availability separately from quality. Inspect private tool choices and preserved scenario references.
- Report median, p95 and maximum measured event latency, cold first response, failed events, input/output tokens and reserved versus settled USD by role. Reconcile against the provider dashboard before extrapolating. Five cases do not establish a model accuracy rate.
