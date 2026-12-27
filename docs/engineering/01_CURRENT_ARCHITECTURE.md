# Second Look at 70a1ab4

The current product is a simulated approval desk for **one preselected mixed pack**. A plausible interpretation can become an approvable plan even when the product was never requested. Treating the chosen card as an assumption is the first redesign priority.

Scope follows CONTRIBUTING.md. Initial main matched origin/main with a clean worktree. No repository AGENTS.md was present. The audit uses demo/dev, synthetic inputs and aggregate scoring. Frozen test conversations, annotations and labels stayed outside manual inspection. References are relative to the repository root.

## From input to recommendation

1. Makefile → secondlook/__main__.py → cli.py serve starts the local API. Hosted startup differs in [deployment](06_DEPLOYMENT_AUDIT.md). secondlook/web/index.html supplies #new-form, #compose and #quantity. web/app.js uses native DOM nodes, fetch and a single state object. web/style.css changes the investigation sidebar into a mobile browse control. The English gloss map covers selected examples.
2. app.js startup posts /api/start. secondlook/api.py opens T02, combines /api/session metadata with cached /api/queue initial actions, and returns a view. secondlook/cases.py exposes 26 demo/dev examples. Sandbox.open_case replaces a named example, incrementing its revision while retaining holds and history. Reloading can therefore replace an edited T02.
3. On T02 with confirmed transfer, type 65 in #qty. app.js submits “Thôi lấy 65 bộ thôi em” through #compose. The browser check in scripts/browser_check.py exercises this correction. POST /api/cases/T02/messages validates role and length, strips text and appends a numbered message under SQLite transaction. A separate GET /api/cases/T02?reader=rules recomputes the view.
4. secondlook/sandbox.py decide caches by thread digest and reader identity. extract/rules.py folds accents with exceptions, filters unrelated sentences, processes role and question context, replaces 120 with 65 and records supersession. domain.py holds one ProductCard, ordered messages, one packs value, receipt, gate, quotes and unresolved notes. Situation separately supplies transfer and extra hold.
5. service.py review calls evidence.py and policy.py with inventory from capacity.py. Hub 1 has 70 packs in this example. A primary plan works regardless of split permission. api.py view includes comparisons, alternatives, hypothetical delivery answers, events, binding and token. app.js refresh and render show **65 packs** and **Send it all from hub 1**. No stock moves on review.
6. make four on unedited T02 gives 70 + 50 against 120. Confirmed transfer consolidates, pending asks dispatch, closed asks the buyer, closed with a 20-unit hold leaves 100 and defers. wording.py creates bilingual clarification or dispatch drafts. Copying a draft never sends it.

## Decision and storage boundaries

| Area | Implementation and consequence |
|---|---|
| Reader selection | api.py create_app and web/app.js #reader default to rules. extract/sql_baseline.py runs conversation_baseline.sql over temporary JSONL in DuckDB, pooling language across turns without evidence. It can be compared but cannot approve. api.py view also computes comparisons when rules are selected. |
| Optional inference | extract/claude.py SYSTEM and payload separate instructions from JSON conversation data. Reading constrains structured output, authority, supersession and quotes. PROMPT_DIGEST covers schema and prompt. sandbox.py uses manifest identity for model reads and plain names for rules/SQL, so revisions to offline readers need new cache keys. |
| Evidence | evidence.py check verifies quotes, source roles, derivable numbers and signed delivery terms. Sales evidence needs a later buyer. service.py routes broken evidence to human review and blocks approval on any issue. Correct quotation alone cannot establish intent. |
| Capacity | capacity.py Inventory uses DuckDB over mini or full Parquet variants, components, stock and reservations. Subtract QC, open reservations and local holds, divide by component requirements and take the minimum whole packs per hub. Explanation can join lines. Never pool loose components across hubs. |
| Routing | policy.py decide handles gates before plans. candidate_plans and blocked evaluate primary, two drops and consolidation across possible receipt and transfer worlds. Outcome-aware routing avoids unnecessary questions. api.py _answers shows alternatives without writing consent. |
| Persistence | api.py defaults to .local/sandbox.sqlite. sandbox.py stores case_state, readings, approvals, holds, releases and events. PUT /api/cases/{id}/situation updates operating facts. POST endpoints under the same case support approve and competing-hold. /api/apply consumes approval, /api/holds/{id}/release releases and /api/reset releases all. GET /api/results serves recorded results. |
| Concurrency | service.py Decision.binding covers conversation, extraction, situation, stock, policy, plan and snapshot revisions. sandbox.py approve verifies token and named approver. apply rechecks under BEGIN IMMEDIATE, refuses stale or reused approvals and replays a matching idempotency key. This is a simulated hold only. |
| Recovery | api.py maps missing case to 404, conflicts to 409, unknown product to 422 and failed Claude reads to 502 without automatic substitution. app.js attempt refreshes STALE/CHANGED. Other errors use notices. Writes and refreshes are separate, with no general expected revision on message append or response sequence guard in refresh. A delayed response mixing cases is a risk to test. |

## Evaluation lineage

SecondLook_Baseline.sql addresses the earlier generated grammar described in RESULTS.md. conversation_baseline.sql, capacity.sql, route.sql and run_baseline.py cover the conversation task. verify.py checks integrity. cases/threads.jsonl has 52 threads expanded into 8 demo, 96 dev and 104 test rows. experiments/audit_baseline.py checks phrase overlap, experiments/run.py crosses readers and policies, scoring/score.py validates manifests and independently scores commitments. experiments/campaign.py and secondlook/spend.py handle the optional paid study. See docs/DATASET.md, docs/EXPERIMENTS.md, eval_protocol.md, POLICY.md and INVENTORY.md for provenance and constraints. README.md and reports/claude-v1 supersede the earlier “Claude has not been evaluated” sentence in RESULTS.md for recorded runs.

### Scope of the original assumptions

POLICY.md fixes a pack at one black, one navy and one grey unit. It assumes on-time direct delivery and no hidden freight cost. Neither is evidence for a live shipment. The same document excludes unresolved custom assortments and prohibits substitution. The UI still requires a style and size, with no out-of-scope product state. A correct capacity calculation can therefore answer the wrong question.

docs/DECISIONS.md diagrams the shared review pipeline. .claude/skills/second-look/SKILL.md wraps CLI review and four for synthetic orders. preview.py is a separate SQL-only tool capable of selecting multiple partitions. Restrict interactive probes to demo and dev. scoring/gallery.py enforces dev-only mismatch export. ROADMAP.md and docs/TECHNICAL_NOTE.md call for independent labeling before stronger performance claims.
