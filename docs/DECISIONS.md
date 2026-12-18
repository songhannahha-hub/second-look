# Architecture and decisions

```
 conversation ──► reader ──► evidence checks ──► possible worlds ──► one next step ──► approval ──► local hold
                  │  supplied SQL                 ▲        ▲                            (a person)   (SQLite)
                  │  turn-aware rules             │        │
                  └  Claude (one call)       stock query   transfer status, extra holds
                                             (DuckDB, read-only)
```

Only the reader can be a model. It sees messages and the product card, nothing else. Everything to its right is ordinary code.

| File | Does | Does not |
|---|---|---|
| `secondlook/extract/` | Turns a conversation into fields with quotes | See stock, transfers or policy outcomes |
| `secondlook/evidence.py` | Rejects invented quotes, borrowed authority, impossible numbers, broken signed terms | Prove a real quote was understood |
| `secondlook/capacity.py` | Counts whole packs per hub from four tables | Pool loose colors across hubs, read order history |
| `secondlook/policy.py` | Tries every way the open facts could turn out | Record any of those guesses |
| `secondlook/service.py` | Joins the steps; the only pipeline | Write anything |
| `secondlook/sandbox.py` | Approvals and holds | Touch seed files |
| `experiments/`, `scoring/` | Predictions, then scoring in a separate process | Get imported by the app |

## Decisions

**One model call, no tool loop.** Everything the model could look up (stock, transfers) is something it should not weigh when reading a sentence. Withholding it also lets one reading serve every stock situation, which is what makes the policy comparison fair. Revisit if readings start to depend on documents outside the thread.

**Compare possible worlds instead of writing a decision table.** The supplied `route.sql` is a table and it is correct. Deriving the same answers from "which plans survive every answer?" explains *why* not to ask, and shows both branches in the interface. A test checks the two agree on 3,900 combinations. Cost: more code than the table. If the policy never changes, the table is enough.

**A middle asking policy.** The brief compares outcome-aware routing with asking whenever permission is missing. Few people would build that, so "ask only if hub 1 is short" is included too.

**A review belongs to one case and one revision.** The approval binds the case ID, version, reader, interpretation, operating conditions, inventory, policy and plan. Each change to an order advances its version. A reset invalidates all pending approvals. Each reservation and release for the same style and size also advances the stock revision, even if the available quantity returns to its old value. The revision comes from two append-only tables. Unrelated products leave it unchanged. This conservative rule costs extra reviews in a busy shop. The sandbox prevents a retry from double-reserving by returning the first result for the same request key and refusing key reuse for a different request.

**Checks read the signed order a second time.** Signed orders here are formulaic English, so a rule can double-check any reader on the term that matters most. If a signed order's terms can't be read, two deliveries need a person.

**SQLite for holds, DuckDB for stock.** DuckDB reads the Parquet snapshots. SQLite gives a write lock that makes check-then-hold a single step.

**No front-end framework.** One page with no build step, so a reviewer needs only Python. React would be worth it once there is a second screen with shared state.

## Reversed along the way

- The rules first dropped all accents. A test showed that this turns "60 bộ mã này" (60 packs of this item) into "bỏ mã này" (drop this item) and "đừng" (don't) into "đúng" (exactly). Accents are now kept for those words where the writer typed them.
- A nonsense quantity first crashed the planner. Readings that fail a check are now stopped before planning.
- Two of eleven deliberate mistakes survived the first test suite, including applying a stale approval whose plan still fit. Tests were added for both.
- An earlier direction checked size-chart edits. This brief replaced it, and none of that code is here.

## Clean-room statement

All conversations, stock and labels are synthetic and came with the kit. No merchant, employer or customer data was used. Typeface: Be Vietnam Pro, SIL Open Font License, in `secondlook/web/fonts`.
