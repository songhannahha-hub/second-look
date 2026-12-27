# Testing strategy

## Reproduce the development baseline

Use a clean checkout of the audit branch on Python 3.12. Run from the repository root. The browser runner starts a private loopback server with an ephemeral port and uses separate in-memory API state. It forces the live reader off. Existing system Chromium is preferred. Install the matching browser through Playwright if Chromium is absent.

```sh
make setup
make kit-checks
make test
make four
.venv/bin/python -m pip install playwright==1.66.1
# Only when system Chromium is absent
# .venv/bin/python -m playwright install chromium
.venv/bin/python -m audit.commerce.run
```

The final command is intentionally red on the baseline. Expect failures F01–F17 and A04–05. Each row shows action, approval eligibility, observed fields and unmet keys. Missing fields are explicit. An exception or incomplete output is a harness failure. The JSON describes desired semantics. When a new schema arrives, map equivalent values in the observation adapter and keep expectations under review. The reply keyword and no-digit checks are coarse smoke tests. They cannot prove empathy or grounding and may reject valid wording. Require bilingual review.

For the original browser suite run the following in an isolated checkout. Use a second terminal for the browser command. Stop the server afterwards. The browser script resets demo state.

```sh
SECOND_LOOK_LIVE=0 .venv/bin/python -c 'import uvicorn; from secondlook.api import create_app; uvicorn.run(create_app(":memory:", "mini"), port=8765)'
SECOND_LOOK_SCREENSHOTS="$(mktemp -d)" .venv/bin/python scripts/browser_check.py http://127.0.0.1:8765
```

Run batch commands only in a fresh archive because make eval clears its two reproduction directories. Never regenerate mini in the source checkout.

```sh
work=$(mktemp -d)
git archive 70a1ab4 | tar -x -C "$work"
ln -s "$PWD/.venv" "$work/.venv"
(cd "$work" && make eval && make mutants)
(cd "$work" && .venv/bin/python generate.py full && .venv/bin/python verify.py full && .venv/bin/python run_baseline.py full && .venv/bin/python -m pytest tests/test_capacity.py::test_mini_and_full_agree_on_the_example_products)
```

## Regression layers

* tests/test_boundaries.py protects supplied files and example isolation. Keep frozen inputs, prompts, reports and original assertions. tests/test_experiment.py and test_saved_campaign.py cover reproducibility and saved results.
* tests/test_decisions.py, test_policy.py, test_capacity.py and test_evidence.py cover decisions, inventory and authority. Add property tests for line conservation, grouped numbers, condition truth tables, mixed-language negation and ambiguous reply references.
* tests/test_sandbox.py and test_api.py cover atomicity, idempotency and stale state. Add concurrent edits, duplicate ingestion, a delayed read after switching cases, failed refresh after successful write, changes to quote expiry, and shared-component competition. Assert no external calls from preview or simulation.
* tests/test_hosted.py checks browser separation and expiry. Add cross-merchant authorization tests and draft restoration under logout and account switch. Exercise keyboard, low bandwidth, touch, real devices and assistive technology in addition to viewport checks.
* tests/test_claude.py and test_campaign.py use offline controls and mock transport. Add malformed operations, unsupported citations, prompt injection in customer data, redacted traces, timeout and ledger recovery. Label reader failures explicitly.

## Evaluation gates

Keep audit/commerce outside cases/, eval/, reports/ and pytest discovery. Use it for debugging and regression only. Recruit independent Vietnamese-speaking reviewers for a consented, de-identified set unseen by developers. Split by merchant and conversation family before tuning. Double-label each turn, adjudicate, freeze input hashes and score once per version. Never use held-out errors for tuning. Count four situations as one correlated conversation for uncertainty.

Measure line-level exact match, permission false grants, unsupported commitments per proposed plan, stale approvals, unresolved-question recall, useful grounded drafts, abstention, latency and cost per resolved conversation. Include failed calls in denominators and report paired conversation intervals. Stop on any wrong commitment, unauthorized consent, draft leak or stale action. Extend the shadow pilot gate in docs/PILOT.md with bilingual review. Passing a small sample is insufficient to establish production safety.

Offline coverage includes the whole deterministic stack, browser, generated inventory, recorded results and mock provider behavior. Only a separately authorized live study can establish current model access, structured response reliability, comparative understanding, actual latency, usage and billed cost. Real inventory freshness, shipping estimates and pricing additionally require merchant systems.
