# Round 6B reconciliation

## What was recovered

Both implementations descend from 47496625c0c4458c248832b22346032b75802eb9. The interrupted Codex branch retained backend commit 7a0af50 and an untracked React workspace plus API and browser tests. They were saved as a63a674a25d396f894ec307a557b73458ea3c23c on feature/second-look-integrated before import. Its earlier run log shows 211 passed and one skip. That count is historical. A recovery bundle retains these commits relative to 4749662.

Git verified the supplied bundle against the existing repository. The isolated original branch feature/second-look-round6a-integration points at 47f5317bb696b31eda5ca3d73e5427785adf9626. Its original bundle and the Round 3 archive remain separate. To keep the 8 MB reference archive out of published history, the readiness branch follows Claude through b839ec5, then reapplies the last documentation commit excluding that archive. The only file difference between 68fc44a and 47f5317 is docs/design/prototype/second-look-round3.zip. This preserves both original refs without merging the two applications.

## Why this desk

| Area | Recovered Codex | Claude and reconciled decision |
|---|---|---|
| Architecture | client and secondlook/desk/api.py, React with scoped FastAPI routes | frontend and secondlook/desk/{app,service}.py separate rendering, merchant operations and model access. Keep one API and the shared Python engine. |
| Safety | Exact offer rendering and an ordered walkthrough | Explicit read holds, merchant attestations and confirmed revision review for arbitrary chats. Keep Claude's offer path and harden contradictory decisions. |
| Language | Recorded commands and controlled mock proposals including earlier P01–12 | Prepared examples, manual reading, bilingual constrained writing and optional live inference. Preserve the old tests on the recovery branch. Neither offline path demonstrates comprehension. |
| Persistence | Header session, separate SQLite draft counter and key replay | HTTP-only demo cookie, per-chat draft revision, order version, session event log. Keep separate revisions and make identical saves idempotent. This is state idempotence, without a second draft event store. |
| Concurrency | Client guards and server revision checks | Store.run transacts one command. Gateway checks cancellation and version. Confirmed inventory is protected by engine transactions. Notes, suggestion and UI metadata can still involve separate writes. A process crash can leave metadata incomplete. |
| Private work | Offline transfer calculator | Keep Claude's calculator and cards. Feed completed cards with route and version into the same chat's assistant context so follow-ups can replace a trial quantity. |
| UX | Responsive prototype port and stitched changes | Preserve the bilingual inbox, evidence links, editable composer, tap targets and independent phone sheet. Fix short-screen scroll anchoring without changing the desktop design. |
| Evaluation | Earlier offline test logs and controlled browser walkthrough | Keep Claude's development adapter and failure injection. No private toolkit files in the tree. See the [metric audit](../evaluation/SMOKE.md). |

## Defects and checks

- A held refusal could be submitted as acceptance. Require a matching held decision, and block acceptance on detected terms even with acknowledgement. The correction UI directs the merchant to record terms or seek a fresh answer. The manual cue list is deliberately conservative and incomplete. A merchant can still misread uncued free text. No model has authority to confirm.
- Repeating an unchanged draft advanced its revision. The transaction returns the existing revision and still rejects conflicting edits.
- An unresolved variant could produce a shelf claim and a customer offer. Unknown combinations now withhold both. A known colour with missing size can prompt a size question. The first fix also suppressed that question, caught by the Chromium calculator check.
- The offline calculator was absent from the private planner's context. A controlled follow-up now uses the earlier route and recomputes from the real order. Private data stays out of the customer thread.
- At 375 × 667 the changing reply panel scrolled the latest message below the viewport. Measured scroll gap was 281 px after the second customer update. Track intentional navigation separately, limit suggestion height and check the end position in Chromium.
- Evaluation-only offer matching ignored unit and trip count. Both now have to match. The smoke guard binds the actual model, selection, immutable claim and ledger. See tests/test_reconciliation.py and scripts/desk_check.py.

## Reproduce

Run make setup then make desk and open http://127.0.0.1:8012/desk/. The checked-in build needs no Node. Use make desk-web to rebuild with Node 22 or later. For offline QA use make test with SL_EVAL_KIT pointing at the private unpacked development toolkit. Install Playwright and Chromium separately for .venv/bin/python scripts/desk_check.py /tmp/desk-shots. The original technical demo remains on make demo.

Only the synthetic single-shop workflow is suitable for local demonstration. Check the latest reply against the customer's actual wording. Use Read it wrong? to repair an interpretation. A workshop delay must reopen review while preserving the original agreement. Show the Demo, live AI off label during any recording. Test a real seller's Vietnamese phrasing, live latency, assistive technology, mobile keyboards and real devices before relying on this for assessment. No external messaging, authentication for real merchants, supplier sync or production fulfillment was enabled.

## Independent results

| Check | Original supplied 6A | Reconciled 6B |
|---|---|---|
| Python with the development kit | 283 passed, 1 skipped | 291 passed, 1 skipped |
| React desk in Chromium | 90 checks | 92 checks, 38 screenshots |
| Full development replay | 80 conversations per mode | Same full-scope counts in all four modes |
| Real provider | No calls | No calls |

The skip is tests/test_capacity.py, which needs the optional full/ inventory files. The 48 additional Chromium checks passed on the original legacy web application, a separate target from the Round 3 React prototype. The rebuilt desk passed TypeScript and Vite compilation. The tests cover bilingual edits, accent-folded search, isolation, manual recovery, exact agreement, confirmation and delay, private calculations, provider faults, interrupted requests and stale responses. Prepared or scripted providers supplied interpretation. The new tests include a cross-day budget reservation, model selection guard and mismatched offer terms.

The GitHub workflow review found tests.yml runs offline for a branch push. demo.yml requires dispatch on main. claude.yml requires an explicit approved dispatch on main or creation of its exact evaluation tag. The readiness branch changes none of those workflows. No tag, deployment or paid job is part of this checkpoint.
