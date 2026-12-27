# Second Look v1 · frontend handoff

Design the chat and evolving order freely. The existing investigation layout is outside this contract. Use **synthetic data only**. The API is a local merchant workspace. It has no customer-facing endpoint, external sending or live AI. All state returned to the operator is private by default.

## Start and replay

From the repository root with Python 3.12, run `make setup` if needed, then:

```sh
.venv/bin/python -m uvicorn secondlook.commerce.api:create_app --factory --host 127.0.0.1 --port 8011
```

Use /docs or /openapi.json for the discriminated request types, full order detail and validation schemas. Use a same-origin development proxy that sends the upstream host 127.0.0.1. The API does not add a public CORS policy.

1. POST /v1/sessions with no body. Save the opaque session value in memory. Start at version 0. Supply X-Session on every other request. Use a fresh session for each independent demo. Do not expose the session in URLs, logs or screenshots.
2. Post each object from [commands.json](examples/commands.json) sequentially to /v1/commands. This creates the Tuấn chat and includes manually supplied readings. It does not infer Vietnamese text. Use fresh state, without other concurrent edits.
3. Compare the responses at versions 3, 6, 8, 10, 12, 14, 19, 22 and 23 with [steps.json](examples/steps.json), which omits conversation history. [confirmed.json](examples/confirmed.json) is the complete version 22 response. Message timestamps vary. The synthetic business calendar starts December 28, 2026.
4. GET /v1/chats/tuan to restore the final state. The confirmed snapshot still shows Saturday, while the workshop now says Monday. Show **Needs review**. There is no verified Monday courier slot.

| Step | What to show |
|---|---|
| 1–2 | Black 5 and white 10, size unknown. Keep the Friday question visible. Never infer a split. |
| 3–5 | Highlight 5 → 7 and 10 → 8, size L, six white available, two short. Ask the workshop privately. Shipping and Friday remain open. |
| 6 | Show a late single option and the alternative of 13 Wednesday and two Saturday. Use the selected option index from the current response. |
| 7 | Schedule acceptance is distinct from the total. Shop covers the extra trip. The full recap is awaiting the customer's answer. |
| 8 | After full acceptance, enable explicit confirmation. Goods 1,575,000đ plus shipping 30,000đ. Show the 1,605,000đ agreement and separate current and incoming holds. |
| 9 | Preserve the earlier agreement and show the new conflict. Get internal evidence, send changed terms and collect fresh agreement. |

## API and event rules

| Method and path | Response and UI use |
|---|---|
| GET /v1/chats?q= | Workspace version and chat summaries. Searches customer names and all messages ignoring case, accents and đ. Private notes and unsent drafts stay out of search. |
| GET /v1/chats/{chat} | Detail with version, conversation, requested order, review, condition_status, can_confirm, proposed_change, reply_state and status. |
| GET /v1/shop | Current catalog, synthetic business date, stock, workshop records, courier slots, fees and business revision. Refresh after operational changes. |
| POST /v1/commands | Submit one merchant or simulated ingestion action. Returns updated detail. |
| POST /v1/proposals | Validate an untrusted reading against a private copy. No write occurs. See [AI contract](AI_CONTRACT.md). |
| GET /v1/chats/{chat}/trials/{index} | Reprice the saved hypothetical order against current facts. Always blocked for confirmation. |

Command envelope for a private draft:

```json
{"key":"unique-per-logical-write","expected":3,"chat":"tuan","action":{"kind":"draft","text":"Dạ anh…"}}
```

The version covers **the whole session** including other chats. Serialize writes. Reuse the same key and body only for an uncertain retry. An exact replay returns the original response, which may be older than the current screen. Ignore responses older than the last known revision or meant for a different session or chat. On switching chats, clear the composer immediately, keep local unsaved edits scoped by session and chat, then restore the target draft. Keep typed text independent of suggestions.

| Action kinds | Meaning |
|---|---|
| open, customer | Create a chat with customer id and name. Append a buyer message only in labelled simulation or attributed intake. Include reply_to_offer only for a direct response to the sent offer's zero-based index. |
| interpret, correct, undo | Apply a trusted structured reading to the oldest pending message, record a merchant correction with reason, or restore the prior draft lines and area. Undo leaves evidence, questions and conditions intact. |
| sent, draft, suggest, private | Mark a merchant message sent with answered question indexes, save unsent text, record an unverified suggestion, or save private input. Copy is local only. None grants customer authority. |
| simulate, reject_change | Save a hypothetical snapshot or restore confirmed lines and area. Rejection does not erase the customer's request or clear the need for review. |
| stock, workshop, courier, price, signed_po, grant | Record shop evidence. Courier replaces the full slot list. A signed PO is trusted document intake only. A grant pays the extra trip or all shipping. |
| offer | **Mark the exact generated terms sent** in the simulation. Select option and scope (schedule or full). This appends a merchant message. Do not invoke for preview, copy or a free-text draft. |
| response | Attest an explicit acceptance or refusal with the offer index and complete direct customer quote. Only a full accepted recap can unlock confirmation. |
| confirm | Merchant action for initial approval or accepting the revised order. Rechecks capacity and records one snapshot with reservations. Never trigger from rendering or model output. |

Use review.blockers as the authoritative list of missing steps, alongside review.next_step. A supported condition indicates availability of evidence, not an approval. Only enable confirmation when can_confirm is true. Display confirmed.offer separately from order. Shop changes conservatively invalidate open offers and flag commitments. Keep the original customer quote accessible from the revision's evidence index and distinguish merchant edits. Do not use translated text as evidence.

## Loading and failures

- Keep the last valid order visible during requests. Disable conflicting writes and show a reading indicator while pending is nonempty. A private note, AI proposal or trial should never populate the customer's composer.
- Keep the suggestion region visible. waiting means the merchant spoke last. reading_required means unresolved input. suggestion_needed means no draft is available. unverified_suggestion and suggestion_stale both require review. No live writer is connected. Show unavailable honestly.
- HTTP 401 requires a valid session. 404 means a missing chat or trial. 422 means malformed fields. 409 detail explains a blocked transition. STALE requires refresh and reapplication, KEY_REUSED requires reconciling the earlier write. Other failures keep the message pending or the last saved state intact. On transport failure retry the identical envelope and refresh.
- Mobile can place private assistance inside an order sheet. Label it in words. Keep customer-facing suggestions, original messages and internal records separate. Use keyboard access and announce changes. Interface translation, pronoun rendering and reply quality are still frontend and AI work.
