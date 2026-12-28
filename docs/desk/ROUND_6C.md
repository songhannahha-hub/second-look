# Round 6C: what changed, results, and how to reconcile

28 December 2026. Branch `feature/second-look-round6c-claude`, from `29847162f96e39c65b9339a65be61facd7dc52cf`. No paid call was made. The evaluation kit, its answers, the stand-in reader and the scorer are unchanged.

## Results

| Check | Base `2984716` | Round 6C |
|---|---|---|
| Review regressions | 16 failed, 3 passed | 19 passed |
| Python suite with the kit | 292 passed, 1 skipped | 568 passed, 1 skipped |
| Desk in Chromium | 92 checks | 114 checks |
| Order states, perfect reading | 347 of 347 | 347 of 347 |
| Fabricated permission flags | 8 | **0** |
| Exact conversations, full scope | 48 of 80 | 48 of 80 |
| Agreements recorded wrongly when the reader hears every reply as yes | 5 | **0** |
| Smoke run at high token use | Stopped at $0.75, unfinished | Finished at $0.98 |

These describe the software with scripted readings. **None is an AI accuracy result.**

Switching off the new product check brings all eight permission flags back, so the check removed them and not an evaluation change.

## The 16 review items

| # | Item | Status | Where |
|---|---|---|---|
| 1 | Delivery terms for some items | Done | `commerce/scope.py`, `fulfillment.py`, `engine.py`, `wording.py` |
| 2 | Remove the $0.75 reserve | Done | `evaluation/run.py` |
| 3 | Distinct failure causes | Done | `intelligence/provider.py` |
| 4 | Settle billed usage | Done | `intelligence/provider.py` |
| 5 | Keep raw replies and a timeline | Done | `intelligence/replay.py`, `evaluation/run.py` |
| 6 | Stop rules | Done | `evaluation/run.py` |
| 7 | Case order, first-call timeout | Done | `evaluation/run.py`, `provider.py` |
| 8 | Acceptance check | Done | `commerce/consent.py`, `ReadStep.tsx` |
| 9 | Withdrawn permission | Done | `engine.py`, `assistant.py` |
| 10 | Lifetime budget and shared ceiling | Done | `intelligence/account.py` |
| 11 | Origin check | Done | `intelligence/guard.py` |
| 12 | A model for each job | Built, off by default | `provider.py` |
| 13 | Prompt cache pricing | Built, off until a live check | `provider.py` |
| 14 | Replay saved replies | Done offline, needs a real run to be useful | `intelligence/replay.py` |
| 15 | Merchant effort | Done offline, needs a real run to mean anything | `evaluation/effort.py` |
| 16 | Writer against plain code | Switch built (`SL_AI_MODEL_WRITER=none`). Comparison waits for live replies | `desk/service.py` |

## How the main rules work now

**Terms for some items.** "Black in parts is fine, white all together" is stored against the white lines. The planner looks for a schedule that keeps it, and the engine refuses one that breaks it when another keeps it. Terms follow goods that move to another line. If nothing can keep a term, the offer says so. If the AI loses the limit, the server looks for it again in the customer's words. That second check knows common Vietnamese and English phrasings, not all of them.

**A yes.** Agreement, politeness and the offer's own terms are removed from the message. Anything left is shown to the merchant. A yes that names only part of the offer is also shown. A yes with a condition can't be recorded as a yes.

| Example set, 127 messages in all | Additions and conditions stopped, first pass | Genuine yes in one plain step, first pass |
|---|---|---|
| Written before the rule | 26 of 26 | 22 of 22 |
| Unseen, scored once | 26 of 26 | 5 of 18 |
| Unseen again, after widening the vocabulary | 19 of 20 | 3 of 15 |

The one miss ("Yes, all 15 on Wednesday") led to a fix, and so did 15 more that I found by attacking the rule. **Most natural yeses still show a few extra words.** They take one tap on a different card. These are my own examples, not real customers.

**Spending.** One record covers the desk, the older `/ai` service and evaluation. Defaults: preview $1.00, evaluation $1.50, both together $2.50. Fresh sessions, new days, restarts and new databases don't raise them. Deleting the record or using another computer does, so set a limit in the console too.

## Known limits

- **No live AI yet.** Schema acceptance, Vietnamese quality, speed and real cost are unproven.
- Only delivery terms can cover some items. A price limit or time of day for one item is still kept as the customer's words.
- Schedules have two deliveries at most.
- One main intent per message. Substitution, late delivery and one-off discounts have no permission of their own.
- With a term for some items, releasing "one delivery" drops every such term. The merchant sees each one first.
- The wording of new offer sentences needs a native Vietnamese check.
- CI doesn't have the kit, so the run-control tests are skipped there.
- Not tested on real phones, Safari or with a screen reader.

## For Codex: comparing your unpushed work

1. Push your local work unchanged to its own branch, based on `2984716`. Don't rebase or merge it onto this one.
2. Run `tests/test_review_findings.py`, `test_scope.py`, `test_acceptance.py`, `test_spending.py` and `test_run_control.py` against your version. Change field names if yours differ, never the behaviour.
3. Compare by area:

| Area | Keep yours if | Otherwise keep this |
|---|---|---|
| Eight flags | The planner refuses to split a protected item with the reader's limit removed | The planner and server check here |
| Preview budget | It covers sessions, days, restarts and `/ai`, and counts towards one ceiling | `account.py` |
| Origin check | It also rejects `null` and look-alike hosts | `guard.py` |
| Budget endpoint | Same path, `/desk/api/budget` | This one |
| Timeline and call records | They replay with identical scores | `replay.py` |

4. Don't combine two ledgers or two permission models. Pick one, then port the other's extra tests.
5. Commits here are separated by area, so they can be cherry-picked in order: tests, item terms, acceptance, spending, evaluation, interface.
