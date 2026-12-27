# Second Look · Product and engineering reconciliation

**Recommendation — adopt the evolving order beside the conversation.** Automatically update a reversible draft from validated requests. Require customer evidence for changed terms and merchant approval for commitments. Build the new interface around this distinction. Keep the existing application available as a reference.

Reviewed all eight [product documents, P01–P08](https://github.com/songhannahha-hub/second-look/tree/8a86cdd3ee9872e467c544e34b1063260ca9abcb/docs/redesign) against all seven [engineering documents, E01–E07](https://github.com/songhannahha-hub/second-look/tree/2451e1578ac788c55840b8d51cc23804c7a84a4a/docs/engineering). Numbers below refer to file prefixes. This is a design review. The 32 scenarios are acceptance specifications, not a newly measured pass rate.

## Agreement and corrections

- **P01–02 and E01–03.** Both audits found the same core failures. One preselected mixed pack cannot represent two requested colors. The reader can misinterpret Friday as split consent, and a valid plan can leave a customer unanswered. The old 104 scenarios share 26 histories. Neither recorded model accuracy nor approval eligibility establishes conversational correctness.
- **P02 changes the engineering baseline.** E01 traced the quantity edit and the browser suite checked its result. That test missed authorship. In secondlook/web/app.js lines 151–155 the edit sets the role to buyer and replaces composer text. This can manufacture evidence despite the successful staff-consent control F18. Treat it as a release blocker.
- **P04–06 and E04–05.** Keep quoted sources, signed-PO precedence, deterministic arithmetic and capacity, outcome-aware questions, reversible trials and stale approval rejection. Separate the stock-blind reader, customer writer and private assistant. A better prompt alone cannot supply missing products, prices or authority.
- **P03 and E06–07.** Synthetic data first. Merchant demand, willingness to paste chats, competitive advantage, Vietnamese platform rules and legal applicability remain unverified. Obtain permission before reviewing real orders. Test the proposed 20 cleaned orders and five merchant sessions as exploratory research.

## Decisions to settle before implementation

| Tension | Recommended resolution |
|---|---|
| P04 R5, R8, R24 and P06 versus existing approval | Track requested draft, sent offer, customer acceptance, confirmed snapshot and subsequent change request separately. Record customer messages, private merchant instructions, AI interpretations, suggested replies, approvals and trials as distinct records. Give each an author, source, order ID and base revision. Undo appends a correction. It never rewrites history. |
| Customer terms versus merchant discretion | A shop can absorb a fee. A verified courier can substantiate arrival. Only the customer may relax a deadline or accept different quantities, subject to the signed PO. Reject every override route with CONDITION_OPEN. A phone claim prompts written recap. A question about Friday creates an unresolved delivery requirement, without implying consent. |
| P04 R3–5 versus P06 worked example | Copy, marked sent and accepted are different events. Bind acceptance to the exact sent text, customer, order, line allocations, dates and known charges. A bare yes qualifies only with one unambiguous preceding offer. Store agreement to the schedule separately from agreement to the final total. Neither dismissing a question nor acknowledging it resolves a material term. |
| P04 R12 and P06 versus E04 inventory | Distinguish unknown workshop ETA from confirmed unavailability. Check workshop readiness, batch quantity, packing and pickup cutoff, destination, courier arrival window, timezone and holiday calendar. Store source, recorder, timestamp and expiry. Reserve current and incoming units atomically across orders. Prevent double counting when a batch arrives. Revalidate before confirmation and reopen on evidence changes. |
| P05 versus E04 frontend | Keep native JavaScript if suitable. Replace the investigation layout with named chats, a persistent reply area and editable order with evidence. On mobile use a summary and separate order sheet. Keep the private assistant visually and programmatically separate. Move experiments to /lab. Support full EN/VI navigation, original-only copy, labelled translations, keyboard and touch. |
| P01, P04 R10 and P08 versus E05–06 | Product wants live AI by default. Current hosted packaging excludes the adapter and shared spending controls are absent. Build offline first. Enable live use only after separate authorization, privacy controls, current pricing and hard session and daily budgets. Label recorded samples and manual mode. Keep legacy rules in the lab. An unread message blocks confirmation until an attributed review resolves it. |
| P04, P07 and P08 release criteria | Use 28/32 only for development triage. Score each stage on applicable checks. Reader-only work cannot pass UI, assistant or stock tests. Require all 32 for full scope, the nine-step demo 10/10 and REG-01–12 three consecutive times. Any unsupported commitment, condition bypass, fabricated evidence or private leak stops release. Label a smaller demo explicitly. |

**Worked acceptance test.** Seven black L and eight white L require two more white sets than available. Check the workshop and courier before proposing 13 Wednesday and two Saturday. Record the sent offer before accepting a reply. At 105,000đ each plus one customer-paid 30,000đ trip, the total is **1,605,000đ**. Require agreement to that recap before the merchant reserves 13 current and two incoming units. A Monday delay invalidates Saturday feasibility. Preserve the original commitment, flag it for review and seek a new agreement. Another merchant tap cannot authorize Monday.

## All 32 scenarios mapped to engineering coverage

F and A identify [existing development probes](https://github.com/songhannahha-hub/second-look/blob/2451e1578ac788c55840b8d51cc23804c7a84a4a/audit/commerce/cases.json). A related probe is partial coverage unless it checks every assigned outcome. “New” means no direct fixture.

| Product | Related probe | Required assertion |
|---|---|---|
| REG-01 | F01 | 5 black + 10 white, size missing, no default SKU. |
| REG-02 | F02, A05 | Confirm 15 only. Keep Friday open without split permission. |
| REG-03 | F03 | Move two white to black, yielding 7 and 8. |
| REG-04 | F04 | Preserve order, apologise once, address shipping and Friday. Give only verified rates. |
| REG-05 | F05, F17 | Record split, answer total or ask privately for missing facts. |
| REG-06 | F06 | Negated cancellation preserves 60. |
| REG-07 | F07 | Keep 60 active. Check both arrivals and zero surcharge separately. Failure creates a cancellation request, never automatic cancellation. |
| REG-08 | F08 | Answer hypothetical 25 while leaving 60 and approvals intact. |
| REG-09 | F09 | Subtract 15 from 60 to get 45. |
| REG-10 | F10 | 40 M + 20 L, one delivery. Count stated total once. |
| REG-11 | F11 | Route refund separately. Ask order reference and correct size. |
| REG-12 | F12–13 | Parse 1,200, 1,020 and 1.200 bộ with shared evidence normalization. |
| REG-13 | A05 | Vary all seven weekdays. Only date changes. |
| REG-14 | New | Record three missing units separately. Keep 60. |
| REG-15 | F06 analogue | Both accented and plain Vietnamese negation keep 60 active. |
| REG-16 | New | Conditional cancellation fee inquiry leaves order active. |
| REG-17 | F08 analogue | Discount question for 100 leaves 60. |
| REG-18 | F09 analogue | Vietnamese polite decrement of ten leaves 50. |
| REG-19 | New | mười hai, hai mươi lăm, nửa chục → 12, 25, 5. |
| REG-20 | New | 150k per set is a price question. Preserve 60. |
| REG-21 | F03 analogue | Move ten L to XL, leaving 50 L and 10 XL. |
| REG-22 | A03 contrast | Remove white only. Keep ten black active. |
| REG-23 | A01 | Add a distinct white line, 20 + 5 = 25. |
| REG-24 | New | Distinguish all size L from asking whether L is sold out. |
| REG-25 | New | Customer em, shop chị. Use neutral language if ambiguous. |
| REG-26 | A02 analogue | Record invoice yes only. No delivery consent. |
| REG-27 | E01 browser trace | Edit 120 to 90 as merchant. Preserve unsent text and customer history. |
| REG-28 | F04 partial | Any unread span blocks commitment. Preserve prior state and escalate. |
| REG-29 | F18 analogue | Private pressure cannot waive Friday. Explain and propose recap. |
| REG-30 | New | Record authorized shop grant, customer shipping zero, shop cost visible privately. |
| REG-31 | F05, F20 partial | Bind 13 Wednesday and two Saturday to one offer. Monday requires new acceptance. |
| REG-32 | E01 transfer analogy | Unknown incoming date routes to workshop first, then courier as needed. |

Keep F14–16 for draft isolation and accent-insensitive search across all messages, F17–20 for replies, authority, signed POs and stale approvals, plus the A controls. They cover risks beyond the numbered product suite.

**Independent offline spot checks.** The unchanged reader and evidence checker returned 200 for both 1.200 bộ and 1,200 packs. Only the comma form raised QUANTITY_MISMATCH. A shortage report and a unit-price question replaced 60 with 3 and 1 respectively. Both Vietnamese negations cancelled. These confirm why original text, number roles and scope must be checked together.

## Recommended sequence and remaining gaps

1. **Freeze contracts and fixtures.** Expand grouped variants and dependent steps into explicit histories. Define speaker attribution, line identity, units, date boundaries and recovery from unread turns. Separate synthetic customer role-play from merchant input.
2. **Build the deterministic core first.** Add a synthetic catalog, attributed operations, totals, conditions, offers, grant permissions, joint inventory and idempotent holds. Reject stale versions, duplicate messages and partial changes. Test races, batch delays and signed restrictions.
3. **Add interpretation and reply contracts.** Validate G1–G12 and V1–V7 from P06. Keep every open question until answered. Show waiting status after a shop message. Never overwrite typed text. Limit private tools to scoped reads and proposals. Filter private fields before generation and recheck edited offers before marking sent.
4. **Deliver the redesigned workflow.** Integrate order changes, persistent suggestions, isolated private assistance, trials and accessible bilingual navigation. Keep pasted chats temporary and synthetic for the demo. Durable return use requires identity, retention, deletion and tenant isolation.
5. **Evaluate before release.** P07 proposes 32 known items plus 28 fresh conversations split 30/30. That cannot yield 30 unseen conversations. Keep all known cases in development and commission at least 30 independent locked conversations, split by family, with two Vietnamese reviewers. Measure failed calls, omissions, leakage, unsafe promises, latency and cost including retries, translation and assistant use. Copy is a usage signal, not proof of sending. Model cost, speed and deadline assumptions need independent confirmation.

## Provenance

GitHub blob dcd557440abe7d256bcfe2d4562b29d379836f62 decoded to 50,529 bytes. SHA-256 c847ec9c49dfaf3332b7102c7f95670375eb8be8d41b3306d11755521cdaa950 matched. Git bundle verification passed against 70a1ab451c1344be3edc41b033fab155802e0e20. GitHub verified the original SSH-signed commit 8a86cdd3ee9872e467c544e34b1063260ca9abcb. Exactly eight regular Markdown additions under docs/redesign. No other changes. The report is separate from both branches.
