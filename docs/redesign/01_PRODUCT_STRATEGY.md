# 01 · Product strategy

## The decision

**Rebuild Second Look around a living order beside the chat.** Each customer message updates a draft order, shows exactly what changed, and produces a reply that answers everything the customer asked. The merchant commits with one deliberate tap.

> **Promise:** Khách đổi ý bao nhiêu lần, đơn vẫn đúng.
> *However many times the customer changes their mind, the order is still right.*

**Do not position it as an AI that answers customers.** That market is already crowded in Vietnam. Position it as the tool that keeps the order right while the conversation changes.

### Decisions confirmed by Hannah, 28 December 2026

| # | Decision | Where it applies |
|---|---|---|
| 1 | The name stays **Second Look** | Everywhere |
| 2 | Assessment deadline: an estimated 28 December, 18:05 Vietnam time. The portal's own expiry decides | [08](08_PRIORITIZED_ROADMAP.md) |
| 3 | Synthetic orders only. No real family conversations until permission is given | [03](03_USER_RESEARCH.md#6-research-to-do-next) |
| 4 | Full Vietnamese and English interface. The assessment uses English, with Vietnamese chats and English translations | R25 in [04](04_PRODUCT_REQUIREMENTS.md) |
| 5 | Accurate orders through change are the main difference. Persistent suggested replies remain a major requirement | R4 |
| 6 | The private merchant assistant is part of the core experience | R23 |
| 7 | Keep counterfactual logic, inventory safeguards, evidence and approval invalidation | [06](06_AI_BEHAVIOR_SPEC.md#counterfactual-decisions) |
| 8 | **A merchant cannot override a customer's condition.** It is verified, or renegotiated with the customer | R24 |
| 9 | The demo resolves replenishment, delivery timing and customer acceptance before confirming | [06](06_AI_BEHAVIOR_SPEC.md#worked-example) |
| 10 | Chat stays as simple as WhatsApp, without losing the operational intelligence | [05](05_INFORMATION_ARCHITECTURE.md) |

### Four decisions that challenge the current product

| Current | Decision | Reason |
|---|---|---|
| The question "when should an AI ask?" leads the experience | It becomes one line in the product: *why I'm asking this* | It is a good mechanism, but merchants don't have that problem. They have a customer waiting |
| Four scenarios, reader choice, SQL comparison, hub controls | Removed from the product. Kept on a separate `/lab` page | They explain the algorithm, not the order |
| Every recommendation needs approval | **Reading is automatic. Commitment is manual.** | Approving routine updates teaches people to click without looking |
| 26 numbered investigations | Four named sample customers, plus **paste your own chat** | Without channel integrations, an inbox is a demo. Pasting makes it usable today |

---

## Who it is for

**Primary persona (assumption, to be tested):** the owner or main sales person of a small Vietnamese clothing seller, who sells wholesale (*sỉ*) and retail (*lẻ*) through Zalo and Messenger, handles conversations personally, and tracks orders in a notebook, a spreadsheet or basic sales software.

Why this persona:
- Wholesale and small-batch orders have several colours and sizes and change often. Order accuracy matters more here than in single-item retail.
- It matches the business you can observe directly through your family.
- Larger shops already have Sapo, Pancake or Haravan, and switching is costly.

**Not for now:** large support teams, marketplace-only sellers, and shops that want fully automatic replies.

## Jobs to be done

**Most important job**
> When a customer messages again about an order, help me answer everything they said and keep the order correct, without rereading the whole chat.

**Secondary jobs**
1. Tell me what is still missing before I can commit.
2. Tell me whether I can actually fulfil this, at the moment it matters.
3. Let me test an option without touching the real order.
4. Show me which customers are waiting and what they need.

**Most frequent workflow:** customer sends a message → merchant sees what changed → adjusts the reply if needed → sends it. The proposed target is under 20 seconds, with no typing in the common case.

---

## Highest-cost failures

Ranked by the damage they cause, not by how often they occur.

| Rank | Failure | Why it is expensive | Seen today |
|---|---|---|---|
| 1 | Promising something the shop cannot do: stock, date, price | Broken trust, and shipping paid both ways on a return | Yes |
| 2 | Shipping the wrong quantity, colour or size | Same costs, plus replacement stock | Yes |
| 3 | Cancelling an order the customer wants | Lost sale | Yes |
| 4 | Ignoring a question or an unhappy customer | Lost sale, public complaint | Yes |
| 5 | Sending one customer's draft to another | Privacy and embarrassment | Yes |
| 6 | Asking an unnecessary question | Delay | Rare. This is the current product's strength |

The current product is optimised for rank 6. **The redesign moves the effort to ranks 1 to 4** and keeps the gains at rank 6.

---

## Positioning and differentiation

Research detail and sources are in [03](03_USER_RESEARCH.md).

| Alternative | What it already does | What I could not find in its public material |
|---|---|---|
| Sapo Chat OmniAI | Unified inbox, AI replies, AI draft order confirmed by the buyer | How the order is handled when the buyer changes it repeatedly |
| Meta Business AI with Haravan | 24/7 Messenger replies, order creation, stock sync, handoff to staff | Same |
| TikTok Shop assistant | Auto-replies and recommended answers | A structured order kept from the chat |
| Shopify Inbox | Suggested replies for staff to edit | Vietnamese. Suggested replies are English-only |
| Notebook and memory | Free, familiar, flexible | Any warning when something is wrong |

I read public pages and did not test these products hands-on. **Absence from a marketing page does not prove that a feature is missing.** Testing Sapo and Pancake with the conversation in [08](08_PRIORITIZED_ROADMAP.md#five-minute-demo) is the first follow-up.

**Four defensible differences**

1. **Changes are first-class.** The model reports *moves, additions and removals*, not a new total. Ordinary code applies them, so "đổi 2 bộ trắng sang đen" can only produce 7 and 8.
2. **The customer's own numbers check the AI.** Vietnamese buyers often restate the total: "tổng vẫn như cũ", "60 bộ: 40 M, 20 L". Each one is a free checksum.
3. **It knows what it hasn't answered.** Unanswered questions stay on a list until a reply covers them. An unread message blocks commitment.
4. **It protects what the customer asked for.** A condition such as "before Friday" stays open until it is verified or the customer agrees to something else. Nobody on the shop's side can wave it through.

---

## Why AI, and what happens without it

| Needs AI | Must not use AI |
|---|---|
| Understanding slang, missing accents, typos, several requests in one message | Adding up quantities and prices |
| Telling a request from a question, a condition or a "what if" | Checking stock |
| Writing a natural reply with the right pronouns | Deciding whether an approval is still valid |
| Reading references such as "cái hồi nãy" (the one from earlier) | Confirming, cancelling or refunding |
| Answering the merchant's unexpected questions from shop data | Marking a customer's condition as met |

**Without AI the product still works as a tool.** The merchant edits the order by hand, stock checks still run, and replies come from templates. The screen says **"AI đang tắt. Đơn chưa được đọc tự động."** (AI is off. This order has not been read automatically.) The app must never quietly replace the AI with rules, because the rules cannot read a two-colour order.

---

## First value and return use

**Immediate value (target: under 30 seconds, no account).** Open a sample customer or paste a real chat. The app shows a correct, itemised order, one highlighted change, what is missing, and a reply ready to send. This works because the merchant can check it instantly against something they already know.

**What brings them back tomorrow.** The list of orders that are not finished: who is waiting, which question is unanswered, what is missing. Proposed first-screen sentence: **"3 khách đang chờ. 1 đơn thiếu size."** (3 customers waiting. 1 order is missing a size.)

---

## What we keep

| Existing contribution | Where it goes |
|---|---|
| Outcome-aware questions ("possible worlds") | Decides **who to ask, or whether to ask at all**: workshop or courier first, customer only if the answer changes the plan. Also powers the assistant's "what if" answers |
| Quoted evidence for every field | Tap any order line to see the customer's words |
| Authority by role | Extended to five authors: customer, merchant, AI, document, warehouse |
| Approval bound to exact state | Behind **Chốt đơn** (Confirm order). Any change reopens it |
| Transactional, append-only holds | Unchanged, extended to several order lines |
| Model never sees stock while reading | Kept. A separate step writes the reply using checked facts |
| Signed purchase order rules | Kept for wholesale, hidden unless a document exists |
| Frozen evaluation and honest limits | Kept, with a new test set. Shown on `/lab` |

---

## Excluded from the first release

| Excluded | Why | Revisit when |
|---|---|---|
| Sending messages automatically | Highest-cost failure, and it removes the main safety property | Unsupported-commitment rate is measured on real chats |
| Live Zalo, Messenger or TikTok connections | Approval and cost barriers. Paste-in tests the value first | Merchants return to paste chats repeatedly |
| Payments, invoices, courier booking | Existing tools do this well | After integration work begins |
| Refund execution | Money and policy risk. The app drafts the reply and flags the case | Policy settings exist |
| Voice notes and images | Real need, separate problem | After text is reliable |
| Two-warehouse planning in the main view | Rare for the persona | Shown only if a shop has two locations |
| Other categories | Focus | The order model already uses general attributes |

---

## Main uncertainties

| Uncertainty | Why it matters | Cheapest test |
|---|---|---|
| Do small sellers lose money to order changes, or mainly to slow replies? | The positioning depends on it | Review 20 past orders with your family's business, once permission is given |
| Will merchants paste chats? | It is the only route in for the first release | Watch five merchants try it |
| Do incumbents already handle repeated changes well? | It could remove the differentiation | Run the demo conversation in Sapo and Pancake trials |
| Can a model produce reliable change operations in Vietnamese? | It is the technical bet | The regression set in [04](04_PRODUCT_REQUIREMENTS.md#regression-set), before building any interface |

**What would change this strategy:** if family and merchant evidence shows that orders rarely change after the first message, build direction B in [05](05_INFORMATION_ARCHITECTURE.md), a simple paste-in helper, and drop the order workspace.
