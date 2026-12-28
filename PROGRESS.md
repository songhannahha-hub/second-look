# Validation record

## Round 6C: reliability before the first live run

Terms can cover some of the items, a yes covers only the exact offer, spending has one lifetime record, and every live call leaves evidence. See [results, limits and reconciliation](docs/desk/ROUND_6C.md) and the [live smoke test](docs/evaluation/SMOKE.md), which is ready and **not yet run**.

## Round 6B offline checkpoint

The original Codex worktree was recovered. See [comparison and results](docs/desk/RECONCILIATION.md) and the [five-conversation plan](docs/evaluation/SMOKE.md). Paid evaluation remains pending.

## Round 6A: the merchant desk (historical record)

The React prototype now runs on the real order engine through one local service. Codex's own Round 6A code was never pushed, so it was rebuilt from the verified prototype archive and commit `4749662`.

| | Status |
|---|---|
| [Merchant desk](docs/desk/README.md) | Working offline: conversations, replies, conditions, approvals, drafts, private help |
| [Recovery, changes and test results](docs/desk/ROUND_6A.md) | 283 Python tests, 90 desk checks and 48 original browser checks passed |
| [Evaluation adapter and live plan](docs/evaluation/READINESS.md) | Checked offline on all 80 development conversations. Not run live |
| Live AI | **Never called in this round.** Two faults that would have broken it were fixed |
| Public deployment | Unchanged |

Next: approve and run the five-conversation smoke test, have a native Vietnamese clothing seller read the wording, then record the demo.

## Public deployment

Render reported a successful deployment of [4406fc8](https://github.com/songhannahha-hub/second-look/commit/4406fc841e3792808568a14cb49fe12a6168d648) to [Second Look](https://second-look-5gdy.onrender.com/). The [public browser check](https://github.com/songhannahha-hub/second-look/actions/runs/50572670019) compared the HTML, JavaScript and CSS against that revision. Chromium opened the desk in two anonymous sessions at desktop and phone widths. It confirmed the offline reader, cookie protections, independent stock holds, all four mobile scenarios and 104 scenario switches across the 26 interactive examples. The displayed application data matched all six recorded Claude reports. The interactive examples are distinct from the 26 test conversations.

[Desktop](docs/img/public/desktop.png) · [Mobile](docs/img/public/mobile.png) · [Recorded results](docs/img/public/results.png)

## Local demo build

The [Render configuration](docs/DEPLOYMENT.md) targets one Free Docker service. Before publication, the local HTTPS container passed 48 Chromium checks and all 104 scenario switches across the 26 interactive examples. Two separate browser contexts confirmed hold isolation. The six recorded model reports matched the repository, with no external requests from the loaded application. The local Python suite passed 157 tests with one full-scale skip.

## Live Claude evaluation

[One GitHub Actions run](https://github.com/songhannahha-hub/second-look/actions/runs/50463075978) completed 150 requests in order, with no failed responses. [The six manifests and aggregate reports](reports/claude-v1/README.md) reconcile to $1.1291692 in token usage at published rates. The dashboard passed 48 Chromium checks with these reports, including request counts and prices for all three models.

## Offline release record

| Check | Observed |
|---|---|
| Local tests, Python 3.12 and 3.13 | 150 tests passed on each version, 1 full-data test skipped on each. The original seven-commit release passed 138 with the same skip. |
| Additional full-scale checks | Generated 15,442,536 rows. Integrity and reservations reconciled. The skipped capacity parity test passed separately on Python 3.13. Legacy SQL matched all 1,202 actions. |
| Original archive identity | Unresolved. Original full-scale byte check failed for regenerated stock and manifest. See [data notes](docs/DATASET.md). |
| Frozen results | Reproduced development and test aggregates on mini. Full SQL matched the same totals. |
| Browser | Original 25 checks passed. Updated 45 checks passed in Chromium, including 320, 390, 1024, 1280 and 1440 px. |
| Mutation baseline | Clean lightweight application caught 11 of 11. The runner now stops before scoring if the unmodified tests fail. An earlier run was discarded because checksum failures masked defects. |
| Container | Built and verified T02 and aggregate report access inside a network-disabled image. |
| CI | [Original seven commits](https://github.com/songhannahha-hub/second-look/actions/runs/50456935242) passed on Python 3.12 and 3.13. See [current workflow runs](https://github.com/songhannahha-hub/second-look/actions/workflows/tests.yml) for later revisions. |

[Original desk](docs/img/before.png) · [Updated desk](docs/img/ask.png) · [Mobile](docs/img/mobile.png) · [Evaluation](docs/img/results.png)

Native-speaker validation, production pilots and cross-browser certification remain open. Offline timings come from the original archive. Claude timings include request pacing.
