# Progress

Restart here: `make setup && make test && make demo`.

## Works, with evidence

| What | Command | Last result (2026-12-19) |
|---|---|---|
| Supplied checks and SQL baseline, mini and full | `python verify.py full`, `python run_baseline.py full` | Reproduced: 77/96 dev, 83/104 test, 1,202/1,202 legacy |
| T02: one conversation, four next steps | `make four` | consolidate, verify_transfer, ask_delivery, defer |
| Offline tests | `make test` | 133 passed |
| Deliberate mistakes caught | `make mutants` | 11 of 11, after 2 survived the first run |
| Browser click-through, desktop, 390 px, 320 px | `python scripts/browser_check.py` | 25 checks passed in Chrome |
| Offline experiment | `make eval` | Rules 96/96 dev, 90/104 test. See `docs/TECHNICAL_NOTE.md` |

## Not done

- **No Claude request has been made.** The reader is tested against a fake server only.
- No Vietnamese speaker has checked the labels, the rules or the drafted messages.
- Not tested: Safari, Firefox, Windows, a screen reader.
- The kit's Parquet files came prebuilt and were not regenerated.

## Test-set record

The rules, policy and checks were frozen at 2026-12-18 22:32 UTC and scored on test once, totals only. `reports/results/test/manifest.json` holds the file hashes. `rules.py`, `policy.py` and `evidence.py` are byte-for-byte unchanged since. Later edits touched the interface, API, wording, a read lock in the sandbox, one temporary-file call in the SQL adapter, and tests. `test_committed_results_still_reproduce` confirms the totals have not moved. No test conversation or test label was opened.

If you tune the rules after seeing this score, record it here. The next test score will no longer be clean.

## Next

1. `ANTHROPIC_API_KEY=... make live-smoke SPEND=--yes-spend` (one request).
2. `python -m experiments.run --split dev --reader claude --live --max-requests 24`, then score with `python -m scoring.score runs/dev-claude --errors`.
3. Change the prompt on dev evidence only. Then freeze and run test the same way with 26 requests, adding `--publish` to the scorer so the page shows it.

## Only a person can do these

- Read all 26 demo and dev conversations, and check the labels against `POLICY.md`.
- Check that the drafted Vietnamese sounds natural and polite.
- Decide whether to spend on Claude, and which model.
- Fill in the authorship section of the README in your own words.
- Make the first commit yourself, after reading the diff.
