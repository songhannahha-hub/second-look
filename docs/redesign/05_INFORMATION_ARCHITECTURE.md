# 05 · Product directions and information architecture

## Three directions

### A · Chat and living order

The conversation on the left, the order beside it. Each message updates the order and proposes a reply.

| | |
|---|---|
| **Structure** | Conversations → one conversation with chat, reply box and order panel |
| **Interaction** | Read → see what changed → edit → copy |
| **AI pattern** | Continuous reading, visible changes, suggested reply, private assistant on request |
| **Strengths** | Makes evolving orders visible. Shows both the product's difference and its safety. Fits how merchants already work |
| **Weaknesses** | More to build. Without integrations, messages must be pasted. Two panels are hard on a phone |
| **Learning curve** | Low. A chat plus an order form |
| **Technical complexity** | Medium to high: order operations, guards, two AI steps |
| **Vietnamese merchants** | Strong for wholesale and small-batch sellers |
| **Five-minute demo** | Excellent. One conversation tells the whole story |
| **Long-term** | Strong. Becomes the layer above messaging and sales software |

### B · Paste-in helper

One box. Paste a chat, get a clean order summary, what is missing, and a reply. No inbox and no stored state.

| | |
|---|---|
| **Structure** | One screen, with recent items below |
| **Interaction** | Paste → check → copy |
| **AI pattern** | One-shot extraction and drafting |
| **Strengths** | Useful today with no integration. Fastest to learn and build. Excellent on a phone |
| **Weaknesses** | Forgets between messages, which is where order errors happen. Easy to copy. Close to what a general chatbot can do |
| **Learning curve** | Lowest |
| **Technical complexity** | Low to medium |
| **Vietnamese merchants** | Strong for very small sellers |
| **Five-minute demo** | Clear but thin |
| **Long-term** | Weak alone, good as an entry point |

### C · Exception queue

AI handles routine conversations by itself. The merchant sees only cases that need a decision.

| | |
|---|---|
| **Structure** | Decision queue → case → resolved |
| **Interaction** | Approve, correct, or take over |
| **AI pattern** | Autonomous agent with escalation |
| **Strengths** | Largest time saving at high volume. Closest to the original "when to ask" idea |
| **Weaknesses** | Needs integrations, trust and measured accuracy that don't exist. Competes directly with Sapo, Meta and MISA. Mistakes reach customers before anyone sees them |
| **Learning curve** | Medium. Merchants must trust work they did not see |
| **Technical complexity** | High |
| **Vietnamese merchants** | Weak now for the owner persona, whose personal relationships matter |
| **Five-minute demo** | Difficult. The best moments are invisible |
| **Long-term** | Strongest, once trust is earned |

## Evaluation

Scores from 1 to 5 are my judgement, not measurements.

| Criterion | Weight | A | B | C |
|---|---:|---:|---:|---:|
| Useful to a real merchant on day one | 25 | 4 | 4 | 3 |
| Prevents wrong commitments | 20 | 4 | 4 | 2 |
| Easy to understand | 15 | 4 | 5 | 3 |
| Different from existing tools | 15 | 5 | 2 | 2 |
| Works in a five-minute demo | 10 | 5 | 3 | 3 |
| Feasible to build well | 10 | 3 | 5 | 2 |
| Long-term scale | 5 | 4 | 2 | 5 |
| **Weighted score** | **100** | **4.15** | **3.75** | **2.65** |

**Sensitivity.** If differentiation is removed, B narrowly beats A (4.06 against 4.00). That is a real warning: A is only worth the extra work if handling changes well truly matters.

## Recommendation

**Build A, and use B as its front door.** Pasting a chat is how messages enter in the first release. This removes A's biggest weakness, since no integration is needed, and tests B's idea at the same time. Move toward C one permission at a time, only after accuracy is measured on real chats.

---

## Which of the nine elements are visible?

| # | Element | Where | When visible |
|---|---|---|---|
| 1 | Customer inbox | Left rail | Always on desktop. Separate screen on mobile |
| 2 | Conversation | Centre | Always |
| 3 | Suggested reply | Above the message box | **Always.** A reply when the customer spoke last, otherwise what the shop is waiting for |
| 4 | Order | Right panel | Always on desktop. Summary strip on mobile |
| 5 | Stock and constraints | On the affected order line | **Only when there is a problem**, or on tap |
| 6 | Private assistant | Bottom of the order panel | **Always.** Input and suggested questions visible. Answers open above it |
| 7 | Recommendations | "Cần bạn" (Needs you) area at the top of the order panel | Only when a decision is needed. One at a time |
| 8 | Evidence and uncertainty | Behind each order line | On tap. Uncertain values are marked without tapping |
| 9 | Approval and undo | Bottom of the order panel. Undo sits beside the change | Always. The button states what is missing |

**Rule:** the screen has one primary action at a time. If the merchant must decide something, that comes first. Otherwise it is the reply. Once everything is complete, it is **Confirm order** (Chốt đơn).

---

## Desktop layout

Assessment view: English interface, Vietnamese chat, English translations. This is the moment after the customer complains about shipping. White in size L has 6 in stock, 8 are needed, and the workshop date is unknown.

```
┌────────────────┬────────────────────────────────────┬────────────────────────────────────────┐
│ Search…        │ Anh Tuấn          [EN | VI]        │ DRAFT ORDER              Total 15 sets │
│                │                                    │                                        │
│ ● Anh Tuấn     │ Thôi em đổi giúp anh 2 bộ trắng    │ NEEDS YOU                              │
│   Shipping?    │ sang đen, tổng vẫn như cũ nhé.     │ 2 white L short. Ask the workshop      │
│   4 min        │ Size L hết nha em.                 │ first. No need to ask the customer yet │
│                │   Please change 2 white sets to    │ [Record answer]  [Other options]       │
│ ○ Chị Mai      │   black, same total. All size L.   │                                        │
│   Size missing │                                    │ Cotton set                             │
│                │ Anh hỏi phí ship bao nhiêu mà em?  │ Black L    5 → 7                       │
│ ○ Cô Hạnh      │ Sao không trả lời anh vậy?         │ White L   10 → 8    ! 6 in stock       │
│   Exchange     │   I asked about shipping. Why      │ ✓ Matches "same total"        Undo     │
│                │   haven't you answered?            │                                        │
│ ✓ Lan Vy       │                                    │ CUSTOMER CONDITIONS                    │
│   Confirmed    │ SUGGESTED REPLY                    │ ○ Before Fri 1 Jan      not verified   │
│                │ Dạ em xin lỗi anh, em trả lời      │                                        │
│                │ chậm ạ. Phí ship nội thành…        │ WAITING FOR AN ANSWER                  │
│                │   I'm sorry for the slow reply.    │ • Shipping fee   • Friday delivery     │
│                │   City shipping is…                │                                        │
│                │ [Send] [Shorter] [Warmer]          │ Goods 1,575,000đ   Shipping: area?     │
│                │                                    │ [ Can't confirm: Friday not verified ] │
│                │                                    │ PRIVATE · customer can't see this      │
│ + Paste chat   │ Write a message…                   │ Ask: How can I deliver before Friday?  │
└────────────────┴────────────────────────────────────┴────────────────────────────────────────┘
```

Vietnamese labels: Draft order *Đơn nháp* · Needs you *Cần bạn* · Customer conditions *Điều kiện của khách* · Waiting for an answer *Khách đang chờ trả lời* · Suggested reply *Gợi ý trả lời* · Private *Riêng tư, khách không thấy* · Paste chat *Dán tin nhắn* · Confirm order *Chốt đơn*.

**Keeping it as simple as WhatsApp.** The centre column is only a chat: bubbles, one message box, one suggestion. All operational detail lives in the order panel, and it shows only what this order needs right now.

"✓ Matches 'same total'" is the checksum made visible: the new lines still match what the customer said.

## Mobile layout

Most sellers in this persona are likely to work on a phone **(assumption)**.

- **Main view:** the conversation, with the suggested reply above the keyboard.
- **Sticky strip at the top:** `15 bộ · 1.575.000đ · Cần bạn 1`. Tap to open the order as a bottom sheet.
- **Change message:** a short bar after each change, `Đen 7, Trắng 8 · Hoàn tác`.
- The private assistant sits inside the order sheet, one tap away, so it can never be mistaken for the customer reply box.
- English translations show under each message and can be turned off.

## Site map

```
/                 Conversations, with 4 sample customers and "Dán tin nhắn"
/c/{id}           Conversation, reply, order
/c/{id}/thu       Trial (what if)
/shop             Products, prices, shipping, policies         (P1 editable, P0 read-only)
/lab              Evaluation, method comparison, how it works  (linked from the footer)
```

`/lab` holds the current Test results page, reader comparison, scenarios and engineer view. They remain valuable to a technical interviewer and invisible to a merchant.

---

## Key interactions

**Evidence.** Tap a line, and the source message highlights with a plain reason: *"Đen 5 → 7 vì khách nói 'đổi giúp anh 2 bộ trắng sang đen'"*. Merchant edits say *"Bạn đã sửa lúc 10:42"*.

**Uncertainty.** No percentages. Three plain states: a normal value, a value with a dotted underline and **"Em đoán, bạn xem giúp"** (my guess, please check), and a blank with **"Chưa có"** (missing).

**Customer conditions.** A short checklist in the order panel, in the customer's terms: *Before Friday: 13 sets ready, 2 not in time*. Each row opens its evidence. There is no "ignore" option. The actions are **Record answer**, **Grant** (only for things the shop controls) and **Make an offer**.

**Private assistant versus reply.** Different place, lock icon, different background, and the text **"Khách không thấy phần này"** (the customer cannot see this). Its answers can propose an order change or a reply, each needing its own tap.

**Why a question is or isn't asked.** One line under the suggestion: *"Chưa cần hỏi giao 2 lần, vì kho đủ hàng"* (no need to ask about two deliveries, stock is sufficient). This is where the original outcome-aware logic becomes visible.

**Trial.** The whole order panel changes background and shows two columns, *Đơn thật* and *Bản thử* (real order, trial).

---

## Language

| Avoid | Use |
|---|---|
| Investigation, case T02 | Customer name |
| Fulfill, Verify, Clarify, Escalate, Defer | Thiếu size · Chờ trả lời · Cần bạn · Đã chốt |
| Hub 1, Hub 2 | The shop's own location names |
| Reader, extraction, gate, superseded | Not shown |
| Append correction | Sửa (edit) |
| Approve this plan, demo initials | Chốt đơn |
| Pack | The product's own unit: bộ, cái, ri |

The interface is complete in both languages (R25). The assessment opens in English. In Vietnamese, interface text addresses the merchant as **bạn**. Have a native-speaking merchant review all wording before the demo.

## Empty, loading and failure states

| State | Behaviour |
|---|---|
| First visit | Conversation with Anh Tuấn already open, first message already read. One line: "Sample shop, synthetic data. Try writing as a customer." |
| Demo mode | A labelled **Play the customer** (Đóng vai khách) box, separate from the merchant's reply box |
| Reading | The message shows "Đang đọc…". The order keeps its last correct state |
| AI error | "Chưa đọc được tin này. Bạn xem giúp." (Couldn't read this message.) Confirmation is blocked. Editing still works |
| Slow start | Sample conversations load without the AI, so something useful is always on screen |

## Accessibility

- Colour never carries meaning alone. Changes use arrows and text, shortages use an icon and words.
- Text contrast of at least 4.5:1, touch targets of at least 44 px, and full keyboard use.
- New changes are announced politely to screen readers, without re-reading the whole page.
