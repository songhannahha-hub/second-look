# 02 · Live product audit

**Audited:** 28 December 2026, https://second-look-5gdy.onrender.com/, Chromium at 1440 px and 500 px wide, plus the repository at `70a1ab4`.

**Short version.** All 18 reported failures were reproduced or confirmed. Eight further problems turned up, and four of them are critical. Most failures are not reading mistakes that a better model would fix. The order model has nowhere to put the right answer.

## How each finding was checked

| Label | Meaning |
|---|---|
| **Live** | Typed or clicked in the deployed app, result seen on screen |
| **Code** | Run through the repository's own reader and `review()` pipeline, outside the app |
| **Predicted** | Not observed. Listed separately in section 6 |

`PROGRESS.md` records `4406fc8` as the deployed revision. The only differences between that commit and `main` are documentation and images, so **Code** results should match the deployed app. I did not retype each of them into the live page.

The first-time assessment (section 1) was completed before opening the README or any docs.

---

## 1. First-time experience, before reading anything

What I saw, in order:

1. A page titled "Order decision lab" with 26 **Investigations** labelled `T01 · M`, `T02 · M`. No customer names.
2. A conversation already open, with staff messages tagged "cannot grant permission".
3. The largest area of the screen headed **"One order, four scenarios"**, with cards A to D reading *Consolidate, Check dispatch, Ask buyer, Defer*.
4. Three controls directly under the recommendation: hub 2 transfer status, hub 2 hold per color, and **Reader: Rules / Supplied SQL / Claude (disabled)**.
5. An "Approve" button near the bottom, asking for "Demo initials".

**What I could not work out from the screen:** who I was meant to be, whether the scenarios were real facts or pretend ones, or what I should do first. The message box is labelled "Try a reply", but its default author is **Buyer**. A merchant would expect to type *their own* reply there. Instead they are writing the customer's lines.

**Time to first useful outcome:** none reached unaided. The app never gave me something I could send to a customer until I selected scenario C.

---

## 2. Reported failures: reproduction results

| # | Input | Expected | Observed | Checked |
|---|---|---|---|---|
| 1 | "em cho anh 5 bộ đen và 10 bộ trắng nhé" | 5 black + 10 white = 15, size open | **10 packs** of "black, navy and grey". Approve available | Live |
| 2 | "Ừ đúng rồi em, giao cho anh trước thứ Sáu được không?" | 15 confirmed, delivery question open | 10 packs kept. **"More than one is fine"** | Live |
| 3 | "đổi giúp anh 2 bộ trắng sang đen, tổng vẫn như cũ" | 7 black + 8 white = 15 | **2 packs**. "10 packs became 2" | Live |
| 4 | "Anh hỏi phí ship bao nhiêu mà em? Sao không trả lời anh vậy?" | Apology and a shipping answer | "These rules found nothing they recognise here." Still recommends fulfilment. **Approve still available** | Live |
| 5 | "Anh đồng ý giao 2 lần nhé, cho anh xin tổng tiền với." | Consent recorded, total answered | Consent recorded, pricing question not mentioned, no reply | Live |
| 6 | "Do NOT cancel. Keep the order active." | Order stays active | Withdrawn | Code |
| 7 | "Two deliveries are fine ONLY if…" | Conditional consent | Withdrawn, and split delivery unconditional | Code |
| 8 | "What if we reduced it to 25 packs? Just exploring…" | Order unchanged | Order overwritten to 25, approvable | Code |
| 9 | "reduce the original 60 packs by 15 packs, not to 15" | 45 | 15, approvable | Code |
| 10 | "60 bộ… 40 bộ size M, 20 bộ size L" | 40 M + 20 L | 60 of the preselected size, approvable | Code |
| 11 | "How do I get a refund? I got the wrong size." | After-sales reply | Asks whether they count in packs or pieces | Code |
| 12 | "1,200 packs" / "1,020 packs" | 1,200 / 1,020 | 200 / 20. Safeguard catches both, but **see N2** | Code |
| 13 | Unsent text, then switch customer | Draft stays with its customer | Text followed me to the next customer | Live |
| 14 | Search `giu chi` | Finds "Giữ chị 120 bộ nha" | No matches | Live |
| 15 | Search `phí ship`, a phrase in the open conversation | Finds it | No matches. New conversations also **never appear in the list**, only in a dropdown | Live |
| 16 | New conversation name | Recognisable | `new-753bd93e9b7d: your conversation` | Live |
| 17 | Default reader | Live AI | Rules (offline). Claude option disabled | Live |
| 18 | Engineering controls in the main view | Hidden | Reader choice, SQL comparison, hub holds, engineer view and evaluation page all exposed | Live |

After failures 1 to 5 I approved the order with initials. The app accepted approval of **2 packs for a customer who wants 15 sets**.

---

## 3. New findings

### N1 · "Before Friday" is read as consent to split delivery · Critical

This is the real cause of failure 2. The reader strips accents before matching, so **thứ Sáu** (Friday) becomes `thu sau`, and **sau** means "later". The pattern for "deliver some first… the rest later" then matches `giao … trước thứ sau`.

I ran the same sentence for every day of the week:

| "60 bộ nha em, giao trước ___ giúp chị" | Delivery permission |
|---|---|
| thứ Hai, Ba, Tư, Năm, Bảy, Chủ nhật | Not agreed (correct) |
| **thứ Sáu** | **More than one is fine** |

"Trước thứ Sáu" is an ordinary thing to ask. Each time, the app records a permission that the customer never gave, and shows the customer's own sentence as proof.

### N2 · `1.200 bộ` passes the safeguard · Critical

Vietnamese writes one thousand two hundred as `1.200`. The app reads it as 200. The evidence check removes commas but turns full stops into spaces, so it finds a "200" in the text and passes it. The safeguard that catches `1,200` therefore **does not** catch the local format.

In the 2,000 style and size combinations I checked, none had 200 packs in stock, so the visible result was "Don't promise this order" rather than an approvable error. Stock hides the bug today. Nothing else prevents it.

### N3 · The merchant's edit is recorded as the customer's words · Critical

Changing "Revise packs" to 90 and pressing **Append correction** adds this to the chat:

> **m5 / Buyer instruction** · Thôi lấy 90 bộ thôi em

The customer never said it. The app then cites it as evidence for the quantity. This breaks the separation between customer message, merchant instruction and approved action, and it damages the product's main claim, which is that every field points to real words.

### N4 · "I didn't understand" does not stop approval · Critical

After failure 4 the app says it recognised nothing in the message, and Approve stays enabled. An unread customer message should always block a commitment.

### N5 · A shortage complaint becomes a new order · High

After a 60-pack order, "Hôm nay nhận hàng thiếu 3 bộ em ơi" (today's delivery was 3 sets short) produces a **3-pack order, ready to approve**. "Lần này 150k 1 bộ hả em" (so it's 150k a set this time?) produces a **1-pack order**.

### N6 · The catalogue contains no white, no prices and no shipping fees · High

The bundled data has three colours (black, navy, grey), one category (`brief`), and no price, shipping or policy fields. **Failures 1, 4 and 5 could not have been answered correctly by any reader, including a perfect one.** The correct answer to "10 bộ trắng" with this data would be "we don't sell white".

### N7 · Shop and customer pronouns are swapped · Medium

The draft generator counts every "anh" and "chị" in the chat. For "em lấy 5 bộ nha chị", the customer is *em* and the shop is *chị*, but the app addresses the customer as **chị**. In Vietnamese this is a noticeable social mistake.

### N8 · Unsent text is destroyed · Medium

With an unsent draft in the box, pressing **Append correction** overwrote it without warning.

---

## 4. Unfamiliar inputs

22 messages I wrote to probe the reader, none taken from the repository. I judged the expected results myself, and they need a second reader.

| Outcome | Count | Examples |
|---|---:|---|
| Wrong, and **approvable** | **9** | "bớt giúp chị 10 bộ" (10 fewer) → 10 instead of 50. "mười hai bộ" (12) → 2. "đổi 10 bộ từ L sang XL" → order becomes 10 |
| Active order wrongly withdrawn | 4 | "Đừng hủy đơn nha em" (don't cancel). "Nếu chị hủy thì có mất phí không?" (is there a fee *if* I cancel?). "thôi không lấy trắng nữa" (drop the white) |
| Hypothetical overwrote the order | 1 | "Nếu chị lấy 100 bộ thì có giảm giá không?" → order becomes 100 |
| Not understood, stopped safely | 4 | "hai mươi lăm bộ", "nửa chục bộ", a three-product order, "lấy như lần trước" |
| Quantity right, but other content ignored | 2 | An address and phone number. A customer complaining that nobody has replied |
| Handled acceptably | 2 | A yes to a question about invoices was **not** treated as consent to split. This is a genuine strength |

---

## 5. Root causes: would switching Claude on fix it?

**Not by itself.** The Claude reader returns the same fields as the rules: one integer `packs`, one delivery term, one status. It has nowhere to write "5 black and 10 white".

| Root cause | Failures | Fixed by enabling the existing Claude reader? |
|---|---|---|
| **The order cannot hold the answer.** One number, one size, one fixed colour mix | 1, 3, 10 | No |
| **Business facts are missing.** No price, shipping, policy or full catalogue | 1, 4, 5, 11, N6 | No |
| **One intent per message.** No place for unanswered questions or conditions | 4, 5, 7, 11 | No |
| **Commitment is not blocked by unread content** | 4, N4 | No |
| **Pattern matching.** Negation, hypotheticals, relative changes, accents | 2, 6, 8, 9, 12, N1, N2, N5 | Probably. Untested, because live reading is disabled |
| **Interface state** | 13 to 16, N3, N8 | No |

### Why the evaluation did not reveal this

Test results shows Sonnet and Opus at **104/104**. The figure is accurate, but it answers a narrower question. I searched the buyer messages in all 52 conversations:

| Everyday content | Conversations out of 52 |
|---|---:|
| Mentions white | 0 |
| Asks for a refund or exchange | 0 |
| Uses "nếu" or "if" | 0 |
| Mentions any colour | 1 |
| Mentions a price or fee word | 5 |

Conversations are 2 to 5 messages long. The benchmark only contains things the data model can represent, so a perfect score is possible while the product fails on its first realistic message. Keep the result as evidence about *when to ask*, not as evidence that the product understands customers.

---

## 6. Observations by perspective

**1. Vietnamese clothing merchant.** The conversations are natural Vietnamese, but every button and explanation is in English. "Hub", "reader" and "pack" are not words a small shop uses. *Bộ* normally means a matching outfit, while the app fixes it as a three-colour pack.

**2. First-time user.** There is no starting point. The most prominent element is a set of hypothetical scenarios, not the customer.

**3. Busy employee.** Nothing shows who is waiting, for how long, or for what. The labels *Fulfill, Verify, Clarify* describe the system's decision rather than the work to do. Five near-identical "120 bộ" previews are hard to tell apart.

**4. Senior AI product manager.** The idea of asking only when the answer matters is original and well tested. It is presented before the viewer has any reason to care about it. The polished evaluation also invites the question of why the live app fails on a simple order.

**5. Sceptical customer.** I would try one message from my own shop. It would fail, and the quoted "evidence" would make me trust the product less, because it shows the right sentence beside the wrong conclusion.

**6. Product designer.** Facts (stock), assumptions (transfer status), experiments (scenarios) and tools (reader choice) sit in one column with equal weight. At 500 px, scenario cards come before the customer's messages.

**7. Adversarial user.** Negation, conditions, hypotheticals and relative changes each break it on the first attempt. See section 4.

### Predicted, not observed

- Two staff working on one conversation would overwrite each other's situation settings.
- Voice notes, stickers and photos, which are common in chat selling, have no path into the app.
- Screen reader users may find the full re-render after each message disruptive.
- The deployment notes say the free host can sleep when idle. An evaluator might leave before it wakes. I did not measure a cold start.

---

## 7. What works and should be kept

| Strength | Evidence |
|---|---|
| Staff cannot consent on a customer's behalf | Roles come from application data, not message text |
| A bare "ừ" counts only for the question it answers | Probe about invoices handled correctly |
| Approval is void when anything it relied on changes | `binding` covers conversation, reading, stock, policy and plan |
| Holds are transactional, repeat-safe and append-only | `sandbox.py` |
| The model never sees stock, so it cannot bend its reading | `extract/claude.py` |
| The system asks only when an answer changes the outcome | 22 needless questions removed, all 10 necessary ones kept, on the synthetic set |
| Limits are disclosed honestly | Contamination and label caveats in `eval_protocol.md` |

These are the foundation of the redesign. See [01](01_PRODUCT_STRATEGY.md#what-we-keep).
