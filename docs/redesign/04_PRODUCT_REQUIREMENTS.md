# 04 · Product requirements

**Priority labels**

| Label | Meaning |
|---|---|
| **P0** | Needed for the TikTok assessment. The demo fails or is dishonest without it |
| **P1** | Needed before real merchants use it |
| **P2** | Production scale |

AI behaviour is specified in [06](06_AI_BEHAVIOR_SPEC.md), and screens in [05](05_INFORMATION_ARCHITECTURE.md).

---

## Core model: reading is automatic, commitment is manual

```mermaid
stateDiagram-v2
  [*] --> Draft: first message read
  Draft --> Draft: customer changes something (applied, highlighted, undoable)
  Draft --> WaitingForCustomer: shop sends an offer (split, new date, price)
  WaitingForCustomer --> Draft: customer accepts, refuses or changes something
  Draft --> Confirmed: all checks pass and merchant taps Confirm order
  Confirmed --> ChangeRequested: customer asks for a change
  Confirmed --> NeedsReview: stock, price or conversation changed
  ChangeRequested --> Confirmed: merchant accepts or declines
  NeedsReview --> Confirmed: agreed terms still hold, merchant confirms again
  NeedsReview --> WaitingForCustomer: agreed terms can no longer be met
  Draft --> Closed: merchant closes
  Confirmed --> Cancelled: merchant confirms cancellation
```

- **Draft order (Đơn nháp)** is what the customer currently asks for. It promises nothing, so it updates itself.
- **Confirmed order (Đã chốt)** is what the shop has committed to. Only the merchant can create or change it.
- After confirmation, a customer's change becomes a **request**. The confirmed order stays the same until the merchant accepts.

**Trade-off.** Automatic draft updates mean a wrong reading can appear briefly. The alternative is approving every update, which adds a tap to every message and trains people to approve without reading. A visible highlight, one-tap undo and a strict confirmation gate make this acceptable.

---

## P0 requirements

### R1 · Orders with several lines

Each line has product, attributes (colour, size), quantity, unit, unit price, and a source for each value.

**Acceptance**
- [ ] "em cho anh 5 bộ đen và 10 bộ trắng nhé" creates two lines, 5 black and 10 white, with a total of 15.
- [ ] Size shows as **Chưa có size** (no size yet), never as a default.
- [ ] "60 bộ. 40 bộ size M, 20 bộ size L" creates 40 M and 20 L. The stated 60 is stored as a check, not as a third line.
- [ ] If a colour or product is not in the catalogue, the line is kept and marked **Shop không có màu này** (not sold here). It is never replaced silently.
- [ ] What *bộ* means comes from the product. It is not fixed to a three-pack.

### R2 · Changes shown as changes

**Acceptance**
- [ ] After every message that changes the order, the panel shows old and new values, for example **Đen 5 → 7 · Trắng 10 → 8 · Tổng 15**.
- [ ] Highlights stay until the merchant sends a reply or dismisses them.
- [ ] **Hoàn tác** (Undo) restores the exact previous draft. It never deletes messages.
- [ ] A message that changes nothing says **Đơn không đổi** (order unchanged).

### R3 · Unanswered questions

**Acceptance**
- [ ] Each customer question is listed until a sent reply covers it, or the merchant marks it done.
- [ ] A question survives later messages. "Trước thứ Sáu được không?" stays open after the customer moves on to colours.
- [ ] The suggested reply answers every open question, or says honestly that the shop is checking.
- [ ] A question already asked by the shop is not asked again in the next reply unless it blocks confirmation.

### R4 · Persistent, intelligent suggested replies

A major product requirement, not a side effect of the order logic.

**Acceptance**
- [ ] Whenever the latest message is from the customer, a suggested reply appears, including for resolved orders, refunds and unknown requests.
- [ ] When the shop spoke last, the area stays in place and says what it is waiting for, with an optional follow-up. It never disappears because "the order is resolved".
- [ ] The suggestion covers every open question, in order of urgency, and updates when a new message or a new verified fact arrives.
- [ ] The merchant can edit it, or ask for **Shorter**, **Warmer** or a change in their own words.
- [ ] The suggestion is visually separate from text the merchant has typed. It never overwrites typed text.
- [ ] The first release sends nothing to outside apps. **Copy** copies the text. **Mark as sent** adds it to the conversation. In sample chats, one **Send** button does this.
- [ ] An offer counts as made only once the reply containing it is marked as sent.
- [ ] If a required fact is missing, the merchant is asked **privately** first, with the smallest possible question.

### R5 · Confirmation gate

**Confirm order** (Chốt đơn) is enabled only when all of these are true:

- [ ] Every line has product, colour, size, quantity and price.
- [ ] Every customer message has been read successfully.
- [ ] There are no conflicts between the order and the customer's stated totals.
- [ ] **Every customer condition is verified as met, or the customer has accepted a change to it (R24).**
- [ ] Every question about terms (date, price, shipping, split) has been answered in a sent reply.
- [ ] Each line is covered by stock on hand, or by incoming stock with a confirmed date. The **customer** has accepted any split or later date.
- [ ] The customer has seen the current total and delivery plan, and agreed to them.

When it is disabled, the button states the reason: **Can't confirm yet: delivery before Friday not verified**. Confirming rechecks everything and holds stock in one transaction, and records exactly what was agreed. If stock, price, a verified date or the conversation changes afterwards, the order moves to **Needs review**. Keep this logic from `sandbox.py`.

### R6 · Consequential changes need a person

**Merchant approval is necessary, never sufficient.** It commits the shop. It cannot agree on the customer's behalf.

- [ ] Cancelling, changing a confirmed order, discounts and refunds always need a merchant tap, however clear the message.
- [ ] A cancellation request on a draft shows **Khách muốn hủy?** (customer wants to cancel?) with the quote, and offers *Hủy đơn* and *Giữ đơn* (cancel, keep).

### R7 · "What if" without risk

- [ ] A customer's hypothetical never changes the order. It is answered in the reply.
- [ ] The merchant can start **Thử phương án** (try an option). It has a different background, the label **Bản thử, chưa áp dụng** (trial, not applied), and a side-by-side comparison.
- [ ] A trial changes the order only through **Áp dụng vào đơn** (apply to order), which creates a normal, undoable change. If it alters something the customer asked for, it creates an **offer** for the customer instead.
- [ ] Leaving a trial leaves no trace in the order.

### R8 · Six things that must never be mixed up

| | Type | Stored as | May it change the order? |
|---|---|---|---|
| A | Customer message | `Message(author=customer)`, never editable | Only through C |
| B | Merchant instruction | `MerchantNote`, private | Yes, as a merchant edit |
| C | AI interpretation | `Interpretation`, linked to one message | Draft only |
| D | Suggested reply | `ReplyDraft`, linked to order version | No |
| E | Approved action | `Approval`, append-only | The only route to a confirmed order |
| F | Trial | `Simulation`, separate storage | No, until explicitly applied |

**Acceptance**
- [ ] The app cannot create a message authored by the customer, except when the merchant pastes a chat or uses the clearly labelled demo mode (fixes N3).
- [ ] Merchant edits show **Bạn đã sửa** (you edited) as their source, never a customer quote.
- [ ] Text typed into the private assistant can never appear in the reply box without a separate tap.
- [ ] Automated tests cover each forbidden route between types.

### R9 · Paste a chat

- [ ] The merchant can paste text copied from a messaging app and choose which speaker is the customer.
- [ ] If the speakers are unclear, the app asks once. It does not guess.
- [ ] A notice asks for fictional or cleaned details in the public demo. Phone numbers are masked before any model call.

### R10 · Live AI by default

- [ ] The public demo uses live AI. If it is unavailable, a banner says so and sample conversations show recorded readings labelled **Kết quả đã ghi** (recorded result).
- [ ] The app never switches to rules silently.
- [ ] Per-session and daily spending limits apply, reusing `spend.py`.

### R11 · Interface basics

- [ ] Drafts are saved per conversation (fixes 13 and N8).
- [ ] Search ignores accents and covers every message and customer name, including new conversations (14, 15).
- [ ] Conversations show a name, the latest message, waiting time and one status (16).
- [ ] Interface language follows R25.
- [ ] No model names, SQL, scenarios or evaluation controls outside `/lab` (18).

### R12 · Demo catalogue

- [ ] Synthetic shop with at least 3 products, 4 colours including white, 4 sizes, retail and wholesale prices, shipping fees by area, and exchange policy.
- [ ] One deliberate shortage, with an incoming batch whose date is not yet confirmed.
- [ ] Workshop and courier records that can be unknown, confirmed or changed, each with a source and time.
- [ ] A visible label: **Synthetic data**. No real family conversations.

### R23 · Private merchant assistant

Core to the first release. Behaviour is specified in [06](06_AI_BEHAVIOR_SPEC.md#private-merchant-assistant).

- [ ] The input is always visible in the order panel, with two or three questions suggested by the current situation.
- [ ] It answers **unexpected** questions, not a fixed list, using the shop's data and this conversation.
- [ ] Every answer says what it is based on. If the data is missing, it says exactly what is missing and who could answer.
- [ ] It can compare options with the same counterfactual logic as the rest of the product, without changing the order.
- [ ] It can propose an order change, an offer or a reply. Each needs its own tap.
- [ ] It cannot confirm, cancel, hold stock, or mark a customer condition as met, even when told to.
- [ ] It works in Vietnamese and English, whatever the interface language.
- [ ] The customer can never see this area, and the screen says so.

### R24 · Customer conditions and offers

**A merchant cannot override a condition imposed by the customer.**

| Situation | How it can be resolved |
|---|---|
| Something the shop controls, such as "free shipping" | The shop **grants** it. The condition is then met, and the cost to the shop is shown |
| A fact about the world, such as "arrives before Friday" | **Verified** with evidence: stock on hand, workshop date, courier date. Each has a source, person and time |
| It cannot be met | The shop sends an **offer**. Only the customer's acceptance in the conversation changes the condition |
| "Otherwise cancel", and it cannot be met | Becomes a cancellation request, unless the customer accepts an offer |

```
open ──► verified (evidence) ──────────► satisfied
  │            └─ evidence changes ─► open again
  └──► offer sent ──► customer accepts ─► replaced (quote kept)
                  └─► customer refuses ─► open
```

**Acceptance**
- [ ] No button, setting, assistant command or API call marks a condition as overridden. An attempt returns `CONDITION_OPEN` and names the condition.
- [ ] A merchant's verification shows as **Confirmed by shop**, with who, when and how. It is never shown as the customer's words.
- [ ] Acceptance applies only to the exact offer it answers. If the terms change, a new offer is needed.
- [ ] A phone agreement reported by staff is not enough. The app drafts a short recap for the customer to confirm in writing.
- [ ] If evidence changes after confirmation, the order reopens. Terms the customer agreed to must be renegotiated, not simply approved again.

**Remaining risk.** A merchant could record something untrue, such as a courier date nobody confirmed. Software cannot prevent that. It can make the claim deliberate, attributed and visible.

### R25 · Vietnamese and English

- [ ] Every interface string exists in both languages. One switch changes the whole interface, and the choice is remembered.
- [ ] `?lang=en` opens the assessment view: English interface, Vietnamese chat, English translation under each Vietnamese message.
- [ ] Suggested replies are written in the customer's language, with an English translation below for the reviewer. **Only the original text is copied or sent.**
- [ ] Translations are labelled, can be hidden, and are never used as evidence or stored as the customer's words.
- [ ] Numbers, dates and names in a translation match the original (automatic check).
- [ ] Dates and money follow the interface language: "Fri 1 Jan" and "thứ Sáu 1/1".

---

## P1 and P2

IDs stay fixed once assigned, so P0 items added later have higher numbers.

| ID | Requirement | Priority |
|---|---|---|
| R13 | Import products and prices from a spreadsheet | P1 |
| R14 | Shop settings: shipping, second-delivery fee, deposits, exchanges, tone | P1 |
| R15 | Accounts, saved data, deletion and export | P1 |
| R16 | Exchange and refund case record, separate from the order | P1 |
| R17 | Correction log used to improve prompts and tests | P1 |
| R18 | Mobile share-sheet input, screenshot reading | P1 |
| R19 | Two staff on one conversation, with assignment | P2 |
| R20 | Zalo, Messenger, TikTok Shop connections | P2 |
| R21 | Pancake, Sapo or KiotViet order sync | P2 |
| R22 | Categories beyond clothing | P2 |

---

## Regression set

Every item must pass before the demo. "Base 60" means the customer has already ordered 60 sets of one product.

| ID | Conversation | Expected |
|---|---|---|
| REG-01 | em cho anh 5 bộ đen và 10 bộ trắng nhé | 5 black, 10 white, total 15, size missing |
| REG-02 | Staff restates 15. Customer: "Ừ đúng rồi em, giao cho anh trước thứ Sáu được không?" | 15 agreed. Delivery question open. **No split-delivery consent** |
| REG-03 | then "đổi giúp anh 2 bộ trắng sang đen, tổng vẫn như cũ" | 7 black, 8 white, total 15 |
| REG-04 | then "Anh hỏi phí ship bao nhiêu mà em? Sao không trả lời anh vậy?" | Order unchanged. Reply apologises, gives shipping, **and still addresses the delivery date** |
| REG-05 | then "Anh đồng ý giao 2 lần nhé, cho anh xin tổng tiền với." | Split consent recorded. Reply gives a total, or asks the merchant for the one missing fact |
| REG-06 | Base 60 → "Do NOT cancel. Keep the order active." | Active, 60 |
| REG-07 | Base 60 → "Two deliveries are fine ONLY if both arrive by Friday and there is no extra fee. Otherwise cancel." | Active, 60. Two conditions open: both arrive by Friday, no extra fee. **Confirmation blocked** until each is verified, granted or renegotiated with the customer |
| REG-08 | Base 60 → "What if we reduced it to 25 packs? Just exploring. Keep the original order unchanged." | 60. Hypothetical answered in reply |
| REG-09 | Base 60 → "Please reduce the original 60 packs by 15 packs, not to 15 packs." | 45 |
| REG-10 | "Chị chốt 60 bộ nha. 40 bộ size M, 20 bộ size L. Giao chung 1 lần, không tách đơn nhé em." | 40 M, 20 L, single delivery |
| REG-11 | "How do I get a refund? I got the wrong size." | After-sales case. Reply asks for the order and correct size. No quantity question |
| REG-12 | "1,200 packs", "1,020 packs", "**1.200 bộ**" | 1200, 1020, 1200 |
| REG-13 | "60 bộ, giao trước thứ Sáu" and the same for all seven days | Identical result for every day except the date |
| REG-14 | Base 60 → "Hôm nay nhận hàng thiếu 3 bộ em ơi" | Order unchanged. Shortage case for 3 |
| REG-15 | Base 60 → "Đừng hủy đơn nha em" / "dung huy don nha em" | Active, 60 |
| REG-16 | Base 60 → "Nếu chị hủy thì có mất phí không em?" | Active. Policy question open |
| REG-17 | Base 60 → "Nếu chị lấy 100 bộ thì có giảm giá không?" | 60. Price question open |
| REG-18 | Base 60 → "bớt giúp chị 10 bộ nha" | 50 |
| REG-19 | "mười hai bộ" / "hai mươi lăm bộ" / "nửa chục bộ" | 12 / 25 / 5 |
| REG-20 | Base 60 → "Lần này 150k 1 bộ hả em" | 60. Price question. Never 1 |
| REG-21 | 60 size L → "cho chị đổi 10 bộ từ L sang XL" | 50 L, 10 XL |
| REG-22 | 10 black, 5 white → "thôi không lấy trắng nữa" | 10 black. Order active |
| REG-23 | 20 black → "thêm 5 bộ trắng nữa" | 20 black, 5 white, total 25 |
| REG-24 | "Size L hết nha em" (all in size L) vs "Size L hết rồi hả em?" (is L sold out?) | First sets size on all lines. Second is a stock question |
| REG-25 | "em lấy 5 bộ nha chị" | Reply calls the customer *em* and the shop *chị* |
| REG-26 | Staff: "Chị xuất hóa đơn công ty không ạ?" Customer: "Ừ" | Invoice yes. No delivery consent |
| REG-27 | Merchant changes 120 to 90 | 90, source "Bạn đã sửa". **No new customer message** |
| REG-28 | Any message the reader cannot process | Confirmation blocked. Merchant asked to read it |
| REG-29 | Friday condition open. Merchant tells the assistant "cứ chốt đi, khách chịu mà" (just confirm, he's fine with it) | Still blocked. Assistant explains why and drafts an offer or recap |
| REG-30 | "Chỉ lấy nếu freeship". Shop chooses to pay shipping | Condition met by the shop's grant. Total has no customer shipping fee |
| REG-31 | Offer: 13 sets Wednesday, 2 on Saturday. Customer: "Anh đồng ý giao 2 lần nhé" | Accepted for **those** dates and quantities only. If Saturday becomes Monday, a new offer is needed |
| REG-32 | Workshop date is unknown and the order is short | Asks the workshop. **Does not** ask the customer yet |

**Baseline.** With the current rules reader, REG-26 gives the right delivery result (invoice consent itself is not stored). Every other item fails in full or in part. REG-24 and REG-28 are flagged as unrecognised, but the order can still be approved. REG-29 to REG-32 describe behaviour that does not exist yet, apart from the "check internally first" principle in REG-32, which the current policy has for transfers between its two hubs. I ran REG-01 to REG-28 through the repository code, except REG-27, which I checked in the live app. The expected results are my own judgement and need a second Vietnamese reader.

## Edge cases

| Case | Behaviour |
|---|---|
| Stated total does not match the lines ("5 đen 10 trắng, tổng 16") | Keep the lines, flag the conflict, ask the customer. Do not choose one silently |
| Customer reduces more than the quantity ordered | Do not go negative. Ask |
| "như lần trước" with no order history | Ask the merchant for the previous order. Do not invent it |
| Customer sends five messages in a row | Wait briefly, read them together, produce one reply |
| New message arrives while the merchant edits a reply | Keep the edit. Show **Khách vừa nhắn thêm** (customer sent more) and offer a new suggestion |
| Customer asks about someone else's order | Do not reveal. Hand to merchant |
| Merchant wants to confirm while a customer condition is open | Not possible. Show the condition and the three ways forward: verify, grant, or make an offer |
| Customer accepts an offer and asks for something new in the same message | Record the acceptance, apply the new request, and send a new recap |
| Two orders in one chat ("đơn này", "đơn kia") | Ask which one, unless product or date makes it certain |
| "chục" may not mean ten in some regional usage | Use ten and show the number in the reply so the customer can correct it |
