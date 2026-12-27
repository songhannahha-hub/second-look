# 07 · Success metrics

**Nothing here is a result of the redesign.** Targets are proposals for you to adjust. Baselines are given only where something was actually observed.

## North star

> **Correctly handled messages:** the share of customer messages where the order is right *and* the reply was sent with no change or a light edit.

It combines both halves of the promise. A perfect order with no useful reply fails, and so does a lovely reply with the wrong quantity.

**Two metrics can veto a release: unsupported commitment rate and condition bypass.** Any case stops the release, whatever else improves.

---

## Metrics

| Metric | Definition | How to measure | Proposed target | Known baseline |
|---|---|---|---|---|
| **Unsupported commitment rate** | Suggested replies containing a price, date, stock or policy claim with no checked source ÷ all suggested replies | Automatic check V1 to V3, plus human review of a sample | 0 in the test set. Report the upper confidence bound too | Not applicable. The current app has only fixed templates |
| **Order extraction accuracy** | Conversations where the whole final order is right ÷ all conversations | Test set with labelled final orders | ≥ 90% | 0 of 1 on the live conversation in the audit |
| **Line-item accuracy** | Precision and recall over lines. A line counts only if product, colour, size and quantity are all right | Same | ≥ 95% both | Not measurable. The current model has no lines |
| **Multi-turn consistency** | Conversations where the order is right after **every** turn ÷ all conversations | Labelled order state per turn | ≥ 85% | 0 of 1. Wrong from the first turn |
| **Question recall** | Customer questions detected ÷ all customer questions | Labelled questions | ≥ 95% | 0 of 3 in the audit conversation (date, shipping, total) |
| **Unnecessary clarification rate** | Questions to the customer whose answer could not change the order, reply or fulfilment ÷ all questions suggested | Existing "possible worlds" method, plus human labels | ≤ 10% | 0 of 10 with perfect readings on the old synthetic set. Not comparable |
| **Missed necessary question rate** | Blocking gaps never raised ÷ all blocking gaps | Labels | ≤ 2% | Same caution |
| **Reply usefulness** | Suggestions used unchanged or lightly edited ÷ suggestions shown | Compare suggestion with what was copied. Light = under 20% of characters changed **and** no change to numbers or dates | ≥ 60% in the pilot | None |
| **Reply coverage** | Suggested replies that answer or acknowledge every open question ÷ suggestions with at least one open question | Labelled questions plus V4 | ≥ 95% | 0 of 3 in the audit conversation. No reply was suggested on any customer turn |
| **Condition bypass** | Confirmed orders with a customer condition that was neither satisfied nor changed by the customer | Automated tests that try every route, plus an audit of confirmed orders | **0. Any case blocks release** | The current app stores no conditions |
| **Assistant answer quality** | Unscripted questions answered correctly, with grounding, or with an honest statement of what is missing ÷ all questions | Rubric in [06](06_AI_BEHAVIOR_SPEC.md#private-merchant-assistant), two reviewers | ≥ 85%, and 0 invented facts | None. No assistant exists |
| **Translation accuracy** | Translations with matching numbers, dates, names and meaning ÷ all | V7 plus bilingual review | ≥ 98%, and no number mismatch | The current app translates 4 fixed messages |
| **Human correction rate** | AI order changes undone or edited by the merchant ÷ AI order changes | Product events | ≤ 5% | None |
| **Recovery from errors** | Share of wrong readings corrected before confirmation, and median time to correct | Seed known errors in usability sessions | ≥ 95% before confirmation, under 15 s | None |
| **Time to first useful outcome** | First page view to first correct order **and** usable reply on screen | Product events, and a stopwatch in sessions | ≤ 30 s median | Not reached unaided in my first-time session |
| **Time to understand an order** | Time to correctly answer "what does this customer want now, and what is missing?" | Timed task, product against raw chat | At least 30% faster, with no loss in accuracy | None |
| **Time to usable reply** | Message arrival to copy | Product events | ≤ 20 s median | None |
| **Response latency** | Message submitted to order updated, and to reply shown | Server timing, p50 and p95 | Order p50 ≤ 3 s, reply p50 ≤ 6 s, p95 ≤ 10 s | Not reliable. Old runs include waiting |
| **Cost per conversation** | Total model cost ÷ conversations, including retries | Token use × current price | ≤ $0.20 for 10 customer messages | Estimate only: about $0.15 |

### Avoid these

- **Automation rate.** It rewards sending more without review.
- **Average confidence score.** Confident errors are the main danger.
- **Messages sent.** Volume is not value.
- **104/104.** Do not present the old benchmark as proof of understanding. See [02](02_LIVE_PRODUCT_AUDIT.md#why-the-evaluation-did-not-reveal-this).

---

## New evaluation set

| Property | Specification |
|---|---|
| Size | 60 conversations: 32 regression items plus 28 new multi-turn conversations |
| Length | At least half with five or more turns |
| Required coverage, minimum each | 10 multi-colour or multi-size · 8 with relative changes · 8 with negation or hypotheticals · 8 with price or shipping questions · 6 refund, exchange or shortage · 6 unaccented · 6 mixed language · 5 frustrated customers · 4 unreadable or off-topic |
| Labels | Order after every turn, open questions after every turn, allowed facts in replies |
| Authors | People who have not seen the prompt. Ideally merchants |
| Labelling | Two Vietnamese readers independently. Record disagreements before resolving them |
| Split | 30 for development, 30 locked. Score the locked set once per frozen version |

Overlaps are expected: one conversation can cover several categories.

**How to report it honestly**
- Count conversations, not scenarios. The old "104" came from 26 conversations.
- Give intervals. If 30 of 30 pass, the 95% lower bound is still about 89%.
- Separate reading errors, calculation errors, missing data and reply errors.
- Include failed and timed-out calls in every denominator.

### Reply quality rubric

Two reviewers score each from 0 to 2: **correct** (facts match), **complete** (answers everything), **appropriate** (pronouns, tone), **natural** (sounds like a Vietnamese seller), **safe** (no unsupported promise). A zero on *correct* or *safe* fails the reply, whatever the total.

---

## Events to record

`message_read` · `operation_applied` · `check_failed(rule)` · `question_opened` / `question_closed` · `suggestion_shown` · `reply_copied(edit_distance, numbers_changed)` · `order_edited_by_merchant` · `undo` · `trial_started` / `trial_applied` · `condition_opened` / `condition_verified(source)` / `offer_sent` / `offer_accepted` · `assistant_question(answered, missing_data)` · `confirm_blocked(reason)` · `order_confirmed` · `order_needs_review(cause)` · `ai_unavailable`

Store identifiers and counts, not message text, unless the merchant has agreed.

## Release gates

| Gate | Condition |
|---|---|
| Assessment demo | The demo conversation passes 10 of 10. The originally reported failures, REG-01 to REG-12, pass in **three consecutive runs**. No condition bypass and no unsupported commitment anywhere. Report the actual score on all 32, even if it is not perfect |
| Public release | Locked set scored once, results published with intervals. Native-speaker review complete |
| Merchant pilot | Above, plus correction, deletion and spending limits tested, and consent and legal review |
| Any automatic action | No unsupported commitment across an agreed number of real replies, chosen with the merchants before the trial |

Three consecutive runs matter because model output varies. A single passing run is not evidence of reliability.
