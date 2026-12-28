# Second Look

[Round 6C changes and results](docs/desk/ROUND_6C.md) is the current status. [Round 6B](docs/desk/RECONCILIATION.md) is history.

**[▶ Watch the narrated 90-second demo](https://cdn.jsdelivr.net/gh/songhannahha-hub/second-look@demo-video-v2/docs/video/second-look-90s.mp4)** · **[Open the live demo ↗](https://second-look-5gdy.onrender.com/)** · [Download MP4 (16.5 MB)](https://raw.githubusercontent.com/songhannahha-hub/second-look/refs/tags/demo-video-v2/docs/video/second-look-90s.mp4)

[![Play the 90-second Second Look demo with English narration and captions.](docs/img/public/watch-demo.png)](https://cdn.jsdelivr.net/gh/songhannahha-hub/second-look@demo-video-v2/docs/video/second-look-90s.mp4)

**When should an AI agent ask instead of act?** A buyer wants 120 mixed three-packs. She hasn't agreed to two deliveries. Before asking again, check whether her answer could change the plan.

The video follows one order through four stock scenarios, traces a decision to the buyer’s Vietnamese reply and shows why a stock change invalidates approval. The Chromium recording pairs the offline app with AI-generated English narration and synchronized captions. The **Test results** tab displays the saved Claude evaluation without making live calls.

**Try it yourself.** No sign-in, installation or API key required. On order **T02**, select **Pending**, then **Blocked**. Watch the next step change from checking with dispatch to asking the buyer. The free host may take a moment to wake up.

[English captions (VTT)](https://github.com/songhannahha-hub/second-look/blob/demo-video-v2/docs/video/second-look-90s.en.vtt) · [Demo script](docs/DEMO_SCRIPT.md) · [Desktop view](docs/img/public/desktop.png) · [Mobile view](docs/img/public/mobile.png) · [Recorded model comparison](reports/claude-v1/README.md)

[Evaluation](docs/TECHNICAL_NOTE.md) · [Architecture](docs/DECISIONS.md) · [Learning guide](docs/LEARNING_GUIDE.md) · [Validation record](PROGRESS.md)

## New: the merchant desk

A living order beside a Vietnamese customer conversation. Each change is stitched to the words that caused it, and nothing can be confirmed until the customer has agreed to the exact terms.

[![An order change stitched to the customer's message](docs/img/desk/desktop-02-change.png)](docs/desk/README.md)

Run `make setup && make desk`, then open http://127.0.0.1:8012/desk/. It works without a key, using prepared examples written by hand. [How it works and its limits](docs/desk/README.md) · [Verification](docs/desk/ROUND_6A.md) · [Evaluation readiness](docs/evaluation/READINESS.md)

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
| Claude Haiku 5.5 | 88/96 | 96/104 | 24/26 | 0/32 |
| Claude Sonnet 5.5 | 96/96 | 104/104 | 26/26 | 0/33 |
| Claude Opus 5.5 | 96/96 | 104/104 | 26/26 | 0/33 |

**Live Claude evaluation.** [One Actions run](https://github.com/songhannahha-hub/second-look/actions/runs/50463075978) completed 150 readings. Returned usage cost **$1.1291692** at published rates. Sonnet and Opus matched every test action. Sonnet cost $0.353384 across development and test, compared with $0.743708 for Opus. Haiku cost $0.0320772 and missed one necessary question. The 104 scenarios use just 26 synthetic conversations. [See the model reports, uncertainty and cost calculation](reports/claude-v1/README.md).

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
| `make eval` | Recompute the offline baselines only |
| `.venv/bin/python -m pytest -q tests/test_saved_campaign.py` | Verify the saved Claude aggregates and cost arithmetic without API access |
| `.venv/bin/python -m scoring.gallery` | Rebuild the development-only SQL failure gallery after evaluation |
| `make mutants` | Check that targeted mistakes cause failures after a clean baseline |
| `python scripts/browser_check.py` | Run against a disposable local sandbox with Playwright and Chromium. Resets holds and refreshes screenshots |

See [data provenance and regeneration](docs/DATASET.md), [experiment controls](docs/EXPERIMENTS.md), [deployment](docs/DEPLOYMENT.md) and the [pilot assessment](docs/PILOT.md). The 52 synthetic conversations have 208 correlated scenarios. The answer key and conversations were AI-generated and await independent native-speaker review. No production orders, customer records or employer data were used.

## What to check in the demo

On **Test results**, switch the routing policy. The top strip uses the reference interpretation to isolate the effect of asking. The reader cards below include extraction mistakes. In **Failure review**, compare an allowed but lower-ranked plan with a proposal that violates a warehouse restriction. All examples in the gallery come from development.

On the desk, approve a plan and change the transfer status. Switching back requires a fresh approval. The [engineering view](docs/img/engineer.png) shows which revision changed and the [hold receipt](docs/img/held.png) shows what was actually reserved.

## Development disclosure

The supplied kit contained synthetic fixtures, policy and baselines. The initial application and tests were developed with Claude Code. Codex assisted with the subsequent audit, interface, cost controls, packaging, tests and documentation. The saved Claude results came from the official Anthropic API. The interactive demo runs offline by default. The bundled font has its own [license](secondlook/web/fonts/OFL.txt). No project-wide license has been selected.
