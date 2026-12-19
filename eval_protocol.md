# Evaluation protocol

The original design predates the turn-aware rules evaluation. This edition clarifies interpretation of phrase overlap and sample size. The partitions, readers and routing rules are unchanged. The original text remains in the initial commit.

## Question

Two separate claims get mixed up easily, so they are measured separately.

1. **Reading.** Does a better reader of messy Vietnamese order chat produce more correct next actions than rules?
2. **Asking.** Given the same reading, does checking every possible answer against stock and transfers avoid questions that could not have changed the outcome, without adding wrong commitments?

Claim 2 does not need a language model. Crediting it to Claude would be wrong, so every reader is crossed with every asking policy.

## Design

| Reader | Asks whenever permission is missing | Asks only if hub 1 is short | Outcome-aware |
|---|---|---|---|
| Supplied SQL (frozen) | yes | yes | yes |
| Turn-aware rules (new) | yes | yes | yes |
| Turn-aware rules without flagged phrases | yes | yes | yes |
| [Claude 5.5 structured reading](reports/claude-v1/README.md) for Haiku, Sonnet and Opus | yes | yes | yes |
| Answer key as reader (upper bound) | yes | yes | yes |

"Asks only if hub 1 is short" is there so outcome-aware routing is not compared only with a policy nobody would defend.

All policies share identical handling of cancelled orders, enquiries, unsettled units and signed-order conflicts. All readings pass through the same evidence checks. One reading per conversation is cached and reused for all four operational scenarios and all three policies. Stock, transfer status and holds never enter the prompt.

## Data and its limits

- 2 demo, 24 dev and 26 test conversations. Each has four operational scenarios, so test has 104 scenarios but only **26 distinct language samples**.
- All conversations and labels were written by an AI assistant. No native speaker has checked them.
- Test is public and fixed. It is not a secret holdout.
- **Possible contamination.** 11 of its 32 phrase rules match no demo or dev conversation and do match test conversations (`experiments/audit_baseline.py`). This overlap alone cannot show intent or measure bias.
- **Prior exposure.** Their author read that SQL file, so those 11 phrases were visible. The third row removes flagged patterns as a sensitivity check. Neither score bounds performance on new language.
- The four scenarios per conversation were chosen by the kit's author. How often a question is unnecessary here says nothing about how often it would be in a real business.

## Measures, always as counts

Correct next action; correct quantity; conversations with all four actions correct; buyer questions asked; unnecessary buyer questions (asked when the reference does not ask the buyer); missed necessary questions; human reviews; model errors; wrong commitments. Latency p50 and p95 with sample size. Tokens and dollars only from real calls.

A **wrong commitment** is judged from the proposed plan, not its label: wrong quantity, more packs than a hub has, hub 2 stock for a hub-1-only buyer, two deliveries without permission, an order that is not an order, or a transfer nobody confirmed. Stock for this check comes from the kit's own `capacity.sql`, not the application's query.

Model refusals, truncations, invalid output and timeouts count as incorrect. They stay in every denominator.

## Order of work

1. Tune rules and prompt on demo and dev only.
2. Freeze: `experiments/run.py` records hashes of code, prompt, inputs and seed data.
3. Score test once per frozen version. Print totals only; test errors are not inspected.
4. Any later change to a reader makes its earlier test score history, and the next one no longer clean.

## What would change the recommendation

- If rules match Claude within a conversation or two, recommend rules and keep Claude for the messages rules flag as unreadable.
- If Claude makes more wrong commitments than rules, do not deploy it, whatever its accuracy.
- If outcome-aware routing adds any wrong commitment over asking, the saved questions are not worth it.
