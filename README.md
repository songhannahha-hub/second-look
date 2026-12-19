# Second Look

**When should an AI agent ask instead of act?** A buyer wants 120 mixed three-packs. She hasn't agreed to two deliveries. Before asking again, check whether her answer could change the plan.

![Order investigation showing a Vietnamese conversation, two warehouses and a question for the buyer](docs/img/ask.png)

[90-second walkthrough](docs/DEMO_SCRIPT.md) · [Evaluation](docs/TECHNICAL_NOTE.md) · [Architecture](docs/DECISIONS.md) · [Learning guide](docs/LEARNING_GUIDE.md) · [Validation record](PROGRESS.md)

## Try it offline

Use Python 3.12 or 3.13 with venv and Make. The lightweight synthetic dataset and Vietnamese fonts are included. Installation needs package access. The demo needs no API key or login.

```sh
git clone https://github.com/songhannahha-hub/second-look.git
cd second-look
make setup
make demo
```

Open http://127.0.0.1:8000 and select **Reset**. Click **Show English** for translations of the opening T02 messages. The first buyer refers to an exhausting previous delivery. That tells us about a preference. The buyer still has to check whether two trips are acceptable for this order.

| Try | Capacity in packs | Next action | Why |
|---|---:|---|---|
| A · Transfer confirmed | 70 + 50 | Consolidate | Two warehouses can supply one delivery |
| B · Transfer unknown | 70 + 50 | Verify with dispatch | The merchant may resolve this internally |
| C · Transfer blocked | 70 + 50 | Ask the buyer | Permission changes whether fulfillment is feasible |
| D · Blocked and 20 held per color | 70 + 30 | Defer | Even an explicit yes cannot cover the shortfall |

Try C, let sales claim approval, then let the buyer answer. Click a quotation to see its source. Change quantity to 65 and watch the alternatives update. Reset restores the selected example and releases **all** sandbox holds. The local desk is single-user. Nothing ships or gets sent to a customer.

## What surprised us about the benchmark

The original SQL matched **1,202/1,202** templated decisions after template inspection. That regression check left the need for a language model unproven. The revised benchmark separates reading evolving commitments from deciding which uncertainty matters.

| Reader with outcome-aware routing | Dev actions | Test actions | All four right | Wrong proposals |
|---|---:|---:|---:|---:|
| Supplied SQL | 77/96 | 83/104 | 19/26 | 6/31 |
| Turn-aware rules | 96/96 | 90/104 | 22/26 | 4/33 |
| Rules excluding flagged phrases | 96/96 | 75/104 | 17/26 | 6/33 |
| Claude Haiku, Sonnet, Opus | Pending | Pending | Pending | Pending |

**Policy finding.** With reference interpretations, asking whenever permission was missing produced 22 unnecessary buyer questions. Outcome-aware routing removed those 22 and retained all 10 necessary questions. This measures deterministic policy in selected synthetic situations. It says nothing about Claude accuracy, real savings or adoption.

**How much evidence is that?** The rules got all four actions right for 22 of 26 conversations, compared with 19 for SQL. The rules improved the number of correct actions on four conversations, did worse on two and tied on twenty. Four variants of one request share the same wording. Treat the table as a comparison on this synthetic set.

**Reader risk.** Four wrong proposals remain with turn-aware rules. A real quote can contain the wrong quantity for the current order. Eleven of 32 SQL phrases matched only test language. Later rules were informed by that SQL. Removing phrases measures sensitivity. It cannot prove intentional leakage or bound unseen performance. Treat these as retrospective comparisons.

![Reader metrics and development error gallery](docs/img/results.png)

## How a recommendation becomes a hold

```mermaid
flowchart LR
  M[Messages and order card] --> R[Rules, SQL or optional Claude]
  R --> E[Check quotes and authority]
  S[DuckDB stock and reservations] --> P[Simulate alternatives]
  E --> P
  P --> D[Next action]
  D --> H[Human approval]
  H --> T[SQLite recheck and hold]
  D -. frozen outputs .-> G[Separate scorer]
```

Claude can propose fields and citations. It cannot compute inventory, approve a plan or reserve stock. The SQL comparison supplies no citations, so it cannot receive approval. Execution rechecks the approved snapshot under a write lock. A proposal in the results table is never a shipment.

## Reproduce

| Command | Check |
|---|---|
| `make four` | T02 without a browser |
| `make kit-checks` | Mini data integrity and SQL |
| `make test` | Offline unit, integration, concurrency and aggregate reproduction checks |
| `make eval` | Refresh disposable runs/repro-dev and runs/repro-test |
| `.venv/bin/python -m scoring.gallery` | Rebuild the development-only SQL failure gallery after evaluation |
| `make mutants` | Check that targeted mistakes cause failures after a clean baseline |
| `python scripts/browser_check.py` | Run against a disposable local sandbox with Playwright and Chromium. Resets holds and refreshes screenshots |

See [data provenance and regeneration](docs/DATASET.md), [experiment controls](docs/EXPERIMENTS.md), [deployment](docs/DEPLOYMENT.md) and the [pilot assessment](docs/PILOT.md). The 52 synthetic conversations have 208 correlated scenarios. The answer key and conversations were AI-generated and await independent native-speaker review. No production orders, customer records or employer data were used.

## What to check in the demo

On **Test results**, switch the routing policy. The top strip uses the reference interpretation to isolate the effect of asking. The reader cards below include extraction mistakes. In **Failure review**, compare an allowed but lower-ranked plan with a proposal that violates a warehouse restriction. All examples in the gallery come from development.

On the desk, approve a plan and change the transfer status. Switching back requires a fresh approval. The [engineering view](docs/img/engineer.png) shows which revision changed and the [hold receipt](docs/img/held.png) shows what was actually reserved.

## Development disclosure

The supplied kit contained synthetic fixtures, policy and baselines. The initial application and tests were developed with Claude Code. Codex assisted with the subsequent audit, interface, cost controls, packaging, tests and documentation. No live Claude results are included. The bundled font has its own [license](secondlook/web/fonts/OFL.txt). No project-wide license has been selected.
