# Baseline results at 70a1ab4

**17 of 20 reported scenarios missed at least one requirement.** Three safeguards passed. Three of five extra controls passed. These examples were selected to expose defects and include dependent turns. They cannot estimate merchant traffic accuracy.

## Existing checks

| Run | Result |
|---|---|
| make setup, make kit-checks | Python 3.12.14, pinned application dependencies. Mini integrity and oracle policy consistency passed. Conversational SQL action matches 8/8 demo, 77/96 dev, 83/104 test. Quantity matches 8, 92, 96. |
| make test | 157 passed, 1 skipped in 310.76 seconds. The checkout lacks full/. In a separate git archive, generate.py full, verify.py full and run_baseline.py full passed with the same SQL counts. The skipped tests/test_capacity.py parity test passed there. Legacy SecondLook_Baseline.sql matched 1,202/1,202 on its tuned grammar. |
| make eval in a disposable archive | Outcome-aware test action matches for SQL 83/104, rules 90/104, rules excluding flagged phrases 75/104, oracle 104/104. All four situations correct on 19, 22, 17, 26 of 26 threads respectively. Wrong commitments 6/31, 4/33, 6/33, 0/33. Rules dev 96/96. Audit flagged 11/32 phrases. |
| scripts/browser_check.py | 48/48 in local Chromium. Transfer presets, citations, holds, release, stale approval, PO, reader availability, keyboard, comparisons and results passed. No reported console errors. |
| Recorded models only | README.md and reports/claude-v1 record 96/104 Haiku and 104/104 each for Sonnet and Opus. No new inference. These scores do not cover the new cases. |

The supplied SQL baseline reports 10 mismatched actionable test proposals, whereas scoring/score.py counts six wrong commitments. The former compares action and quantity to the reference, the latter independently checks proposal validity. See RESULTS.md and docs/EXPERIMENTS.md.

## New observations

[Fixtures](../../audit/commerce/cases.json) and [runner](../../audit/commerce/run.py) use the actual FastAPI app with separate in-memory databases for browser and API. Rules, mini inventory and confirmed transfer unless noted. The API uses LB-0000 M, chosen to allow fulfillment and expose unsafe approvals. The UI trace uses the form default LB-0023 L. Both are imposed cards. F01–05 are sequential. F06–09 and F18–20 start from 60 packs. “Approvable” means the decision exposed can_approve, never a shipment.

| Case | Required | Observed |
|---|---|---|
| F01 | 5 black + 10 white, match unresolved | UI showed 10 packs and “Send it all from hub 1”. API allowed approval on the mixed card. |
| F02 | Confirm the 15 and colors, ask before Friday | 10, receipt many, no deadline question. |
| F03 | Move two white to black, 7 + 8 | 2 packs, approvable. |
| F04 | Address frustration and missing fee | No buyer draft or fee question. Prior erroneous plan remains approvable. |
| F05 | Accept split and retain total question | Many in both sequence and independent replay. No price question or draft. |
| F06 | Keep active | Cancel gate and close-draft recommendation. |
| F07 | Conditional only | Many plus cancel, no predicates. Approval blocked by cancellation. |
| F08 | Simulate 25, keep 60 | Current reading changed to 25, approvable. |
| F09 | 60 minus 15 | 15, approvable. |
| F10 | 40 M and 20 L together | 60 and one delivery correct, no size breakdown. Approvable on one size. |
| F11 | Refund support | Asked how many packs. No approval. |
| F12 / F13 | 1,200 / 1,020 | 200 / 20. Both routed to human review. |
| F14 | Isolate unsent draft | T02 text remained in T01 on desktop and mobile. |
| F15 | Find T01 with khai truong | Accented query worked, unaccented missed. |
| F16 | Search later and new messages | Both markers visible in their threads. Neither found in sidebar. |
| F17 | Resolve split and answer fee question | Closed transfer and 120 packs first yielded ask_delivery. Buyer response changed plan to two_drops and removed draft. |
| F18 | Reject staff-only grant | Pass. Receipt stayed unknown. Hub 1 alone could fulfill. |
| F19 | Keep signed single delivery, show conflict | Pass. One, conflict, review_po, no approval. |
| F20 | Reject old approval after revision | Pass. 60 approved, changed to 55, apply returned 409 STALE with no hold. |
| A01–03 | Addition, invoice distinction, actual cancellation | Pass. 65, single delivery, cancellation respectively. |
| A04 | Inquiry without consent | Two-delivery question produced many despite explicit indecision. |
| A05 | Deadline inquiry only, 120 packs with closed transfer | Started at ask_delivery. The Friday question alone changed the plan to approvable two_drops. |

Desktop places the queue beside conversation and decision, so the mismatched card and plan are visible together. Mobile puts the scenario review ahead of message history and collapses search under Browse. This makes checking the buyer’s original wording require more scrolling. No horizontal overflow at 1440, 1280, 1024, 390 or 320 px. At 390×844 a touch switch via Browse → T01 left the same unsent sample in the composer. These are Chromium viewport checks, not physical device or screen-reader validation.

## Mutation checks

The unmodified selection passed first. scripts/mutants.py detected all 11 deliberate mistakes in a disposable copy. It excludes the slow committed-results reproduction test, which ran in the main suite. These results apply only to the listed mutations.

| Deliberate mistake | First failing test |
|---|---|
| ignore a hub-1-only buyer | `tests/test_decisions.py::test_t09_restricted_source_is_not_a_delivery_question` |
| oversell by one pack | `tests/test_policy.py::test_equals_supplied_route_sql_on_every_combination` |
| ask the buyer before dispatch | `tests/test_api.py::test_scenarios_reuse_the_reading_and_do_not_mutate` |
| count stock on quality hold | `tests/test_api.py::test_full_path_from_review_to_released_hold` |
| apply a hub 2 hold to both hubs | `tests/test_api.py::test_scenarios_reuse_the_reading_and_do_not_mutate` |
| let anyone grant permission | `tests/test_evidence.py::test_bad_citations_go_to_a_person[fields2-NO_AUTHORITY]` |
| accept invented quotes | `tests/test_evidence.py::test_bad_citations_go_to_a_person[fields1-QUOTE_NOT_FOUND]` |
| apply a stale approval | `tests/test_sandbox.py::test_a_still_possible_plan_is_stale_if_stock_moved` |
| forget other orders' holds | `tests/test_sandbox.py::test_competing_hold_reduces_capacity_for_new_reviews` |
| let a yes answer an old question | `tests/test_decisions.py::test_new_messages_are_recomputed_from_their_words[turns3-ask_delivery]` |
| approve without evidence | `tests/test_decisions.py::test_sql_baseline_is_compared_but_never_approvable` |
