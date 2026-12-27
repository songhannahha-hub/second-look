# Second Look intelligence · local developer guide

Round 4B builds on the [order engine](../engine/CONTRACT.md). This standalone FastAPI service uses its SQLite workspace, typed commands, validation and fulfillment review. It leaves the existing public app, DuckDB benchmarks and design prototype alone. Use fictional data on a trusted local machine. See the [React handoff](HANDOFF.md), [example payloads](examples.json) and [verification notes](VERIFICATION.md).

## Run offline

From the repository root with Python 3.12, run the following commands.

```sh
make setup
make kit-checks
make test
.venv/bin/python -m experiments.intelligence_dev --limit 12 --private
SL_AI_LIVE=0 .venv/bin/python -m uvicorn secondlook.intelligence.api:create_app --factory --host 127.0.0.1 --port 8011 --no-access-log
```

Open http://127.0.0.1:8011/docs locally. The dry run plans up to 36 requests and sends zero. Offline sessions support chat intake and inspection. Generation returns an explicit error. HTTP mocks in tests exercise the pinned SDK and a scripted provider supplies typed outputs. None is a language benchmark.

## Model configuration and costs

Checked Anthropic's [model catalog](https://platform.claude.com/docs/en/models/overview), [pricing](https://platform.claude.com/docs/en/about-claude/pricing), [structured outputs](https://platform.claude.com/docs/en/build-with-claude/structured-outputs), [schema constraints](https://platform.claude.com/docs/en/build-with-claude/structured-outputs/schema-rules) and [Python SDK](https://platform.claude.com/docs/en/api/sdks/python). The existing anthropic 2.23.0 client transforms Pydantic schemas and sends Messages requests with JSON schema output_config, global inference and standard tier. The adapter validates parsed results again. Schema compilation, account access and quality still need a live check. Earlier models can have stricter schema complexity limits.

| Server setting | Meaning |
|---|---|
| SL_AI_LIVE | Default disabled. Only 1 enables configuration |
| ANTHROPIC_API_KEY | Server secret from a secret manager. Never provide it to React, Git or a fixture |
| SL_AI_MODEL | Default claude-sonnet-5-6. Also allowlisted claude-sonnet-5-5 |
| SL_AI_CONFIRMED_PRICES | Must equal the selected ID after reviewing current standard global prices. Both configured at USD 2 input and USD 10 output per million tokens |
| SL_AI_SESSION_MICRO | Lifetime limit per session in micro-USD, default 1000000 ($1) |
| SL_AI_DAILY_MICRO | UTC day limit across all sessions sharing this file, default 3000000 ($3) |

Use one durable .local/intelligence.sqlite for all workers and the runner. Deleting, copying or separating databases breaks shared limits. Configure provider-side spend limits too. Each call reserves estimated upper cost under BEGIN IMMEDIATE using UTF-8 prompt and schema bytes plus 8,192 overhead, capped at 64,000, and up to 2,400 output tokens. Usage settles in ai_usage. Missing or invalid usage retains the hold. This is a conservative local estimate, subject to provider billing changes. No caching writes, extended context, web tools or automatic retries. Each SDK request uses a 35-second timeout. A timeout or cancellation can still incur a charge. Explicit retries use a fresh key and budget reservation. Job status and usage tables support diagnosis without logging message bodies.

For a **future authorized paid check only**, enable the server settings above in an isolated shell. Run the dry command with --yes-spend added, starting with --limit 1 and omitting --private. The runner shares the ledger and creates isolated synthetic conversations. It prints synthetic responses for manual grading. Keep output private. Increase the limit only after reviewing evidence, language, unknowns, question coverage, prices, scope and costs. The numeric comparison covers two line quantities only. A safe hold can have no preview. Record semantic and safety outcomes independently. Run --private for the six development questions. Never use these cases for a final blind evaluation.

## Responsibility boundaries

- [Reader](../../secondlook/intelligence/reader.py) sees the oldest pending buyer message, 24 recent turns plus referenced evidence, prior revisions, preferences, responses and product terminology. No private assistant or supply targets. Analysis includes a Reading, digit roles, spoken numerals, exact quotes, language, tone, address, offer response and answer link. Canonically equivalent quotes map to original code-point offsets. Repeated ambiguous quotes fail. Missing roles, conflicting totals, unsupported arithmetic and invalid authority cannot update a draft. Some written numbers and implied quantities require manual clarification.
- [Writer](../../secondlook/intelligence/writer.py) asks the model to select a bilingual composition from generated clauses. The server controls all displayed wording and inserts mandatory topics. This trades expressive range for paired, inspectable claims. Unknown charges remain merchant checks. A generated clause never closes a customer question. Shortening can leave an already minimal reply unchanged.
- [Assistant](../../secondlook/intelligence/assistant.py) sees the actual order and last 16 private turns among 60 recent successful jobs in this chat. It selects at most five distinct tools from history, changes, interpretation, availability, catalog, pricing, delivery, workshop, permissions, constraints, inbox and trial. The inbox exposes only operational summaries. A prior scenario reference is resolved by index and version. Replacements change the prior operation then reapply to the real base. Trials include shortages, drop costs and unmet conditions. Earnings use constrained arithmetic without inventing cost basis. Other private prose is checked for cited keys and numeric tokens. This cannot prove semantic entailment. Keep it advisory.
- [Provider](../../secondlook/intelligence/provider.py) redacts common emails, phones, long IDs and some addresses. Masked targets need local review. This is partial minimization. Free text can still identify people. Data sent to the provider is external processing. SQLite stores raw messages, bearer sessions and private history in plaintext. Before real use add authenticated merchant roles and channel verification, encryption, retention and deletion, abuse protection, trusted operational ingestion, spend reconciliation and stuck-job recovery. No production authorization or background queue is supplied.
