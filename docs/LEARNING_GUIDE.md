# Learning guide

## Follow one request: T08, transfer not possible

The buyer first says "gộp 1 chuyến" (one trip) and later "Thôi tách 2 chuyến cũng đc" (all right, two is fine).

1. **The page asks.** `refresh()` in `secondlook/web/app.js` calls `GET /api/cases/T08`. `view()` in `secondlook/api.py` passes it to `Sandbox.decide()` in `secondlook/sandbox.py`.
2. **Has this conversation been read already?** `_reading()` looks it up by a hash of the messages. Changing the transfer status keeps the hash, so a model would not be called again. Adding a message changes it.
3. **Reading.** `extract()` in `secondlook/extract/rules.py` goes through messages in order. m1 sets delivery to `one`. m3 matches the `MANY` pattern, so `_set_receipt()` replaces it and stores the old words as superseded. The supplied SQL joins all messages into one string, so it cannot know which came last.
4. **Checking the evidence.** `check()` in `secondlook/evidence.py` confirms both quotes exist, come from the buyer, and that 120 follows from the cited text.
5. **Counting stock.** `Inventory.capacity()` in `secondlook/capacity.py` finds the offer made of exactly one black, one navy and one grey, then takes the scarcest color in each hub: 70 and 50.
6. **Deciding.** `decide()` in `secondlook/policy.py`. Permission is known and the transfer is closed, so there is one world. Two deliveries are allowed in it. The result is `two_drops`, 70 then 50.
7. **Approving.** The page receives a token, a hash of `Decision.binding`. `approve()` recomputes the decision and compares the token. `apply()` does it again inside `BEGIN IMMEDIATE` and writes one row to `hold`.

Try it: `.venv/bin/python -m secondlook review T08 --transfer closed`, then with `--reader sql`.

## Three ideas to be able to explain

**Worlds.** An open fact is a set of possibilities. A plan that survives all of them needs no question. If no plan survives any of them, a question is useless. Only the middle case is worth a person's time. `worlds_for()` builds the set and `blocked()` tests one plan in one world.

**Why 104 is really 26.** If the reader misunderstands one conversation, up to four scenarios fail together. Treating them as independent would make the result look about four times better supported than it is.

**What the checks can't see.** `test_known_gap_a_real_quote_can_still_be_misread` shows a reading that passes every check and is wrong. The buyer's "Ừ" agreed to two invoices. Real quote, real authority, wrong meaning.

## Debugging exercise

In `secondlook/extract/rules.py`, delete the line `asked = None` inside `extract()`. Run `make test`. One test fails. Before reading it, work out which conversation would now be misread and why. Then put the line back.

## Change a policy yourself

The merchant now wants a safety buffer: never plan to use the last 5 packs at hub 1.

1. Write the test first in `tests/test_policy.py`: with capacities 70 and 50, an order of 70 is no longer `primary`.
2. Add the buffer as a parameter to `decide()`, default 0. Think about where to subtract it so that the interface still shows true stock.
3. `test_equals_supplied_route_sql_on_every_combination` must still pass at 0.
4. Include the buffer in `Decision.binding`. What goes wrong if you forget?

Then decide: with a buffer of 5, what should happen to T02, which needs exactly 120 of 120?

## Five questions to be ready for

1. Your outcome-aware policy has no model in it. What is Claude for?
2. The rules scored 96/96 on dev. Why don't you trust that, and what did test show?
3. How do you know the SQL baseline saw the test set, and how does that affect your own rules?
4. Two orders are approved at the same moment for the last 120 packs. Walk through what happens.
5. The model cites a real quote from the buyer and is still wrong. Where does the system catch that, and where doesn't it?

## How a reviewer could attack this

- The same assistant wrote the conversations, the labels and the rules. Shared habits would inflate every score.
- 26 conversations can't separate two good readers. Four better, two worse is close to a coin toss.
- The four situations were picked so that questions are often needless.
- The scorer and the app use different stock queries but the same policy document. If the policy is wrong, both are wrong.
- The distributed test set cannot guarantee unseen language. Aggregate reproduction verifies consistency. A future claim of generalization needs fresh independent conversations.

## Walk the implementation

**From SQL to packs.** Open secondlook/capacity.py and find the parameterized query. Follow the offer through components, stock and reservations. For each color subtract quality holds, open reservations and local holds, divide by units per pack and round down. Take the minimum within each hub before summing. If one color is exhausted, a surplus of another cannot make a pack. Run make four and predict what happens if 21 units of each color are held. Check using .venv/bin/python -m secondlook review T02 --transfer closed --hold 21.

**Reading and authority.** Follow OrderThread and Extraction in domain.py into evidence.check. A sales suggestion can locate the question answered by the buyer. It cannot grant permission itself. Try replying yes after an unrelated question. Trace the difference between validating a quote and establishing what it meant. Follow superseded spans to the prior message.

**Paid boundary.** Read ClaudeExtractor.manifest and _request. The official SDK receives JSON for a product and messages. Its structured response must parse, then pass the same checks as rules. Trace a timeout in tests/test_claude.py. Why retain a reservation when no response arrived? The provider may have performed billable work. Why hash the model and schema as well as the conversation? A changed reader could interpret identical text differently.

**Execution.** In service.Decision.binding identify the conversation, reading, stock, situation, policy and plan. Then follow Sandbox.approve and apply. SQLite BEGIN IMMEDIATE serializes writers. An idempotency key makes a retried execution safe. A fresh execution still needs a valid approval. In two concurrent transactions, explain which stock snapshot the second writer observes. The local approver's typed name is a simulation, not authentication.

**Product exercise.** Add a hypothetical cut-off after which no transfer is possible. On a separate experimental branch, extend Situation, update policy.decide, include the new condition in the API and explorer, and bump the policy version. Write boundary tests immediately before and at the cut-off. A change after approval must invalidate it. Keep the frozen reports unchanged and evaluate the modified policy on new development fixtures.

**Debug the study.** Start with a new development-only case. Hold extraction fixed and vary transfer status. Then hold transfer fixed and change buyer permission. Explain which experiment isolates the router. Describe why 104 outcomes cannot support 104 independent samples and why four wrong proposals deserve attention even with high action accuracy.

**Design review.** Why keep the existing browser client? Its small state model supports scenario changes and citations directly. Moving arithmetic into a second frontend implementation would create two sources of truth. Why keep a separate scorer? It needs privileged reference access. A development-only export lets reviewers inspect mistakes without adding answer files to the running service.
