# The merchant desk

[Round 6B recovery and verification](RECONCILIATION.md) supersedes earlier recovery status.

A living order beside a customer conversation. The React interface and its API are one local FastAPI service.

```sh
make setup
make desk        # http://127.0.0.1:8012/desk/
```

No key, no Node and no network are needed. The built interface is committed. Conversations, orders and drafts are kept in `.local/desk.sqlite`, and a browser returns to its own session. **More → Restart the demo** opens a fresh shop. Add `?lang=vi` for the Vietnamese interface.

## Who decides what

| | Does | Cannot |
|---|---|---|
| AI reader | Proposes what one message means, with exact quotes | Change an order that fails any check, accept an offer, drop a condition |
| AI writer | Chooses among sentences the server wrote from checked facts | Write a price, date or promise |
| AI assistant | Picks read-only tools and explains their results | Touch the order or the customer's composer |
| Order engine | Every quantity, price, total, stock hold, date and approval | |
| Merchant | Checks consent, conditions and derived numbers. Confirms | Remove a customer's condition or confirm without an exact yes |
| Browser | Shows the server's view and sends requests | Calculate, or send a price, wording or approval state |

## What happens to a message

1. It is stored. If it directly follows an exact offer, it is linked to that offer. A link isn't a yes.
2. The reader proposes operations with quotes. Code checks the quotes, every number, line references and totals.
3. **Clean** readings change the draft at once, with Undo and "Read it wrong?" beside the message.
4. **Held** readings wait for one tap: consent, a refusal, new terms, a cancellation, a withdrawn yes, quantities worked out from words ("half as many"), or text hidden from the AI.
5. **Unclear** or failed readings change nothing. The reply asks the customer, or the merchant records the meaning by hand. If the customer writes again first, the unclear message stays listed and blocks confirming until it is explained or settled.

## Agreements

- Exact dates and the exact total are offered separately when the plan misses a request or needs two trips.
- The server writes the offer. Editing it turns it into ordinary text, and no offer is recorded.
- A yes counts for that offer only. Changing lines, dates, fees, stock or conditions ends it. A thank-you, an ordinary question or an unrelated shop update doesn't.
- A condition the engine can't check ("under 1.5 million", "only after 6 pm") is stored in the customer's words. It blocks the order until the merchant says it can be met **and** the customer accepts an offer that states it.
- If a message seems to carry a condition, deadline or cancellation and the merchant records none, the app asks once more and keeps a visible note.

## Modes

| Status | Reading | Replies | Private questions |
|---|---|---|---|
| `recorded_example` (default) | Prepared examples for the sample customers. **Written by hand, not by a model** | Standard wording from checked facts | Built-in questions and the calculator |
| `live` | Claude | Claude chooses the sentences | Claude, plus everything above |
| `model_unavailable` | By hand | Standard wording | Built-in questions and the calculator |

Live mode needs `SL_AI_LIVE=1`, `ANTHROPIC_API_KEY` and `SL_AI_CONFIRMED_PRICES` equal to the model. See `.env.example`. The service reserves the worst-case cost before each call and refuses calls over the limit. **Live mode has not been run in this round.**

## A five-minute recording

| Time | Show |
|---|---|
| 0:00 | Anh Tuấn's first message, the order beside it, the suggested reply. Send |
| 0:30 | Play "Friday?", then "2 white to black, all L". Point at the stitched line, the struck numbers and "2 short" |
| 1:15 | Private assistant: "What if the 2 short ones switch to black?" The real order doesn't move |
| 1:45 | He complains about shipping. The reply apologises and answers first |
| 2:15 | Workshop and courier answer. Two trips, with the late part named |
| 2:45 | He agrees to two trips. Show that the app asks *you* to check his words, and that dates aren't the total |
| 3:30 | Final terms, his yes, Confirm |
| 4:00 | Play → Workshop delay. The order reopens and says the old yes no longer counts |
| 4:30 | A message of your own, in live mode if you have enabled it |

With live AI off, say so in the recording. The dark strip shows "Demo, live AI off".

## Working on it

| Path | |
|---|---|
| `secondlook/desk/service.py` | Every action. The interface and the evaluation adapter both call it |
| `secondlook/desk/view.py` | Next step, checklist, delivery options, inbox order |
| `secondlook/desk/app.py` | HTTP routes. API docs at `/desk/docs` |
| `secondlook/desk/prepared.json`, `sample.json` | Prepared readings, fictional customers |
| `secondlook/intelligence/phrases.py`, `secondlook/commerce/wording.py` | All customer-facing sentences |
| `frontend/` | React 19, TypeScript, Vite. `make desk-web` rebuilds into `secondlook/desk/static` |

`npm run dev` in `frontend/` proxies the API to port 8012.

## Limits

- **AI quality is unmeasured.** No live call has been made with these prompts.
- The Vietnamese wording needs a native clothing seller. Start with `phrases.py` and `wording.py`.
- One discount for one order, a negotiated unit price, deposits, two addresses, pickup, invoices and delivery hours have no field. They are recorded as the customer's words or left to the merchant.
- A signed document is entered by the merchant. The app doesn't read files.
- Free-form replies are limited to the server's sentences, so unusual questions get "let me check".
- Messages the merchant types themselves have no translation.
- Private live questions and the calculator don't share memory: after a calculator trial, "now try four" won't refer to it.
- Local and single-merchant. There is no real messaging channel, login, encryption or data deletion. Use fictional data only.
- Checked in Chromium only. Not checked: Safari, Firefox, real phones, screen readers.
