# 08 · Prioritized roadmap

**Deadline: an estimated 28 December 2026, 18:05 Vietnam time. The portal's own expiry decides, so check it before planning the day.**

## What to build first

**The order engine, with no interface.** Give it a conversation, get back the order after every turn, the open questions, the customer's conditions, and what changed. Run it against the regression items in [04](04_PRODUCT_REQUIREMENTS.md#regression-set).

Reasons:
1. It is the largest uncertainty. If a model cannot return reliable operations in Vietnamese, the plan changes and no interface work is wasted.
2. It fixes the root cause. Every visible failure in the demo conversation comes from the order model or missing data.
3. It is easy to test, and it gives you a strong before-and-after story.

**Checkpoint after step 2, on all 32 items.** 28 or more → continue. 21 to 27 → improve the prompt and checks, then rerun. Below 21 → keep the demo conversation and the reported failures reliable, and describe the rest honestly as work in progress. Any condition bypass is a stop, whatever the score.

---

## Assessment-critical (P0)

Sizes are relative: S, M, L.

| Order | Work | Requirements | Size | Done when |
|---:|---|---|---|---|
| 1 | Order lines, operations, conditions, offers and calculator in plain code. Synthetic catalogue with white, prices, shipping, workshop and courier records | R1, R2, R12, R24 | L | Arithmetic and "no override" tests pass without AI |
| 2 | New reader and checks G1 to G12, run on the regression set | R1, R3, R8 | L | Checkpoint above |
| 3 | Reply writer and checks V1 to V7, with English translations | R3, R4, R25 | M | No unsupported claims on the regression set |
| 4 | Conversation screen: chat, persistent reply, order panel, highlighted changes, conditions, undo | R2, R4, R5, R11 | L | The nine-step worked example runs end to end |
| 5 | Confirm order, connected to existing counterfactual, hold and stale-approval logic | R5, R6, R24 | M | Confirms at step 8 and not before. Reopens at step 9 |
| 6 | Private merchant assistant with read-only tools and `compare_plans` | R23 | M | Answers the five example questions and three unscripted ones |
| 7 | English and Vietnamese interface | R25 | S | One switch changes every string. `?lang=en` opens the assessment view |
| 8 | Live AI with spending limits, recorded fallback | R10 | S | Works with AI on and off, and says which |
| 9 | Move the evaluation and method comparison to `/lab`. Add new results | R11 | S | No engineering controls in the product |
| 10 | Two or three more sample customers | R11, R12 | S | Each shows a different need: missing size, exchange, confirmed |
| 11 | Paste a chat | R9 | M | **Cut first** |
| 12 | Separate trial screen | R7 | M | **Cut second.** The assistant already answers "what if" without touching the order |

**Never cut:** 1 to 6, and 8. The living order, persistent replies, the private assistant and the confirmation rules are the product.

**Smallest honest version.** One sample customer, the nine-step conversation, a live reply and assistant, the English interface, and the reported failures fixed.

### Suggested clock

These are buffers to protect the submission, not estimates of how long the work takes.

| By | State |
|---|---|
| 12:00 | Checkpoint decided. Scope fixed |
| 15:00 | No new features. Demo conversation run ten times |
| 16:00 | Backup recording saved |
| 17:00 | Submitted, leaving about an hour for portal problems |

### Working alongside the Codex engineering audit

Compare Codex's findings with [02](02_LIVE_PRODUCT_AUDIT.md) before implementation starts. Where they disagree, reproduce the case and follow the evidence. Agree on one owner for each file, so that two tools do not rewrite the same code.

Do not patch the old interface. Fixes such as per-customer drafts and accent-free search belong in the new one.

---

## Before real merchants (P1)

| Work | Why |
|---|---|
| **Ask your family for permission**, then review 20 cleaned orders | Tests the central assumption. Nothing real is used before that |
| Five merchant sessions | Same |
| Native-speaker review of wording and labels | Current labels were AI-generated and unreviewed |
| Independent 60-conversation evaluation | Makes accuracy claims credible |
| Product import, shop settings | Replies are only as good as the facts |
| Accounts, deletion, privacy notice, legal check | Real chats contain personal data |
| Phone layout, screenshot input | Likely main device |
| After-sales cases | Common and sensitive |

## Production (P2)

Channel connections, sales software sync, multiple staff, monitoring, other categories. Add automatic sending last, one narrow case at a time, such as order status questions.

---

## Five-minute demo

One customer, one conversation, one confirmed order. English interface, Vietnamese chat, English translations. Synthetic data, said out loud. Step numbers refer to the [worked example](06_AI_BEHAVIOR_SPEC.md#worked-example).

| Time | Show | Say |
|---|---|---|
| 0:00 | Anh Tuấn's chat | "My family runs a garment business in Vietnam. Customers order in chat, and they change their minds. The order lives in someone's memory. This is synthetic data." |
| 0:20 | **Steps 1 and 2.** Two lines appear, size missing, Friday condition opens | "Five black, ten white. It doesn't guess the size. And 'before Friday' is now a condition that stays open until it's settled." |
| 0:50 | **Step 3.** 5 → 7, 10 → 8 | "The AI reports the *change*, and code does the arithmetic. He also said the total is the same, so the customer is checking the AI for us." |
| 1:20 | Two white sets short. "Ask the workshop first" | "It doesn't ask him to accept two deliveries. Our workshop might solve this without him. That was the question I started this project with." |
| 1:45 | **Step 4.** The complaint and the suggested reply | "He's annoyed. The reply apologises, answers shipping, and remembers Friday." |
| 2:10 | **Private assistant:** "How can I get everything there before Friday?" | "I can ask anything here, and the customer never sees it. It compares real options from stock and dates, and tells me what it doesn't know." |
| 2:45 | **Step 6.** Record the workshop and courier answers. 13 verified, 2 not in time | "Now we know. Thirteen make it, two don't. So now his answer matters, and it drafts the offer." |
| 3:10 | Tap **Confirm order**. It refuses | "I'm the merchant, and I still can't confirm. He asked for Friday. I can verify it or ask him. I can't decide it for him." |
| 3:25 | **Steps 7 and 8.** He accepts, asks for the total, then agrees to it. Confirm succeeds | "He accepts those exact dates, then the total. Now it confirms, and the stock is held." |
| 3:55 | **Step 9.** Workshop delay. Order reopens | "If a fact changes, the approval expires. And I can't just approve again, because he agreed to Saturday." |
| 4:10 | `/lab`: before and after | "My first version scored 104 out of 104 and failed on a two-colour order. The benchmark only contained what my data model could express. So I rebuilt the model, then the test." |
| 4:40 | Tools, limits, next step | "Claude reads and writes. Code calculates and checks. I haven't tested this with merchants yet. That's next." |

**The 4:10 moment is your strongest evidence of product judgement.** It shows you finding a flaw in your own success metric and acting on it. Use new numbers only after you have measured them.

**Making it fit.** Eight customer messages with live AI could use up a lot of the five minutes. Load the first message before you start, keep the later ones ready in **Play the customer**, and rehearse with a timer. If it runs long, start at step 3 with steps 1 and 2 already in the chat.

**Backup plan:** a recorded run of the same conversation, labelled as recorded. Open the site a few minutes early in case the free host is asleep.

### Likely questions

| Question | Direct answer |
|---|---|
| Sapo and Meta already do this. Why build it? | They compete on replying automatically. I focus on orders that keep changing. I still need to test their products side by side, and I'd say so |
| Why not let the AI do everything? | The costly errors are promises. I'd automate one narrow case at a time after measuring it |
| Why can't the merchant override a condition? | It isn't the merchant's condition. They can pay for shipping or confirm a date, but only the customer can accept something different |
| Why not one prompt? | The reader shouldn't see stock, or it may read the message in the convenient way. The writer needs stock. The assistant sees private data, so it must stay away from customer replies |
| How does it apply to TikTok Shop? | In some Southeast Asian markets, TikTok Shop penalises slow replies and excludes chats resolved automatically. Drafts sent by a person fit that rule. I haven't confirmed the Vietnamese version |
| What did AI tools do? | Be specific and accurate. The README already discloses Claude Code and Codex. Add this phase |

---

## Risks

| Risk | Early sign | Response |
|---|---|---|
| Not enough time | Checkpoint not reached by midday | Move to the smallest honest version |
| Reader unreliable on relative changes | Below 28 of 32 at the checkpoint | Improve checks, ask more often, protect the demo path |
| Latency makes the demo feel slow | Order update above 3 s median | Show the order before the reply. Try a smaller model for the writer |
| Assistant invents an answer | Any claim without a source in testing | Restrict it to tool results. Prefer "I don't have that" |
| Reply sounds like a translation | Native reader rewrites most suggestions | Improve examples |
| Public demo spending | Daily limit reached | Session limits, recorded samples |
| Orders rarely change in reality | Family review shows few changes | Change direction early. This is a good result, not a failure |

## Still open

1. **Exact portal deadline.** Please confirm it.
2. **Spending limit** for live AI in the public demo.
3. **When to replace the public site.** The current deployment stays unchanged until you decide.
