# SQL Solved My First Benchmark. When Does an AI Agent Actually Need to Ask?

The first hypothesis was that an inventory agent would need a language model to understand the request and choose a fulfillment plan. After inspection of the synthetic templates, a DuckDB query matched all 1,202 legacy decisions. That was a useful regression check. It gave little evidence that language reasoning was necessary. Five million historical orders made the dataset bigger without making the request grammar harder.

The second version uses short Vietnamese order chats where people change their minds, answer a different question from the one that matters, and complain about last month. It also adds a second problem: even a correct reading can lead to a pointless question.

## A question is only worth asking if the answer changes something

In the main example, a buyer wants 120 packs and puts off saying whether two deliveries are acceptable. Hub 1 can make 70, hub 2 can make 50. The conversation never changes. The right next step does:

| Transfer from hub 2 | Extra hold | Next step | Why |
|---|---|---|---|
| Confirmed | 0 | Combine into one delivery | Works whether the buyer says yes or no |
| Not yet known | 0 | Ask dispatch | Dispatch may settle it without the buyer |
| Not possible | 0 | Ask the buyer | Now the answer decides |
| Not possible | 20 of each color | Don't promise | Only 100 packs exist; no answer helps |

The program answers the open question both ways and checks which plans survive.

## What was measured

26 test conversations, each in four situations. That is 104 scenarios but 26 samples of language.

| Reader | Asking policy | Right next step | Needless buyer questions | Wrong commitments |
|---|---|---:|---:|---:|
| Supplied SQL | only if it matters | 83/104 | 4 | 6 of 31 plans |
| New turn-aware rules | only if it matters | 90/104 | 1 | 4 of 33 plans |
| Same rules, flagged phrases removed | only if it matters | 75/104 | 5 | 6 of 33 plans |
| Claude Haiku 5.5 | only if it matters | 96/104 | 0 | 0 of 32 plans |
| Claude Sonnet 5.5 | only if it matters | 104/104 | 0 | 0 of 33 plans |
| Claude Opus 5.5 | only if it matters | 104/104 | 0 | 0 of 33 plans |
| Answer key | whenever permission is missing | 82/104 | 22 | 0 of 23 plans |
| Answer key | only if hub 1 is short | 86/104 | 18 | 0 of 27 plans |
| Answer key | only if it matters | 104/104 | 0 | 0 of 33 plans |

**The saved questions come from the policy, not from a model.** With perfect reading, checking whether the answer matters removes all 22 needless questions and keeps all 10 necessary ones. The same policy took the rules reader from 26 needless questions to 1.

**Rules do not travel well.** The new rules scored 96/96 on the conversations used to write them, then 90/104 on test, or 75/104 without phrases their author could have picked up indirectly. Compared with the supplied SQL by conversation, they were better on 4, worse on 2 and the same on 20. That is not a convincing win.

**Four proposals had the wrong quantity.** The aggregate scorer identifies that consequence. It cannot tell us which linguistic mistake caused it. An independent regression test illustrates one risk of relying on citations. A real quotation can answer a question about invoices while leaving delivery permission unresolved.

## Contamination, and what it does to the table

The supplied SQL has 32 phrase rules. Eleven of them match nothing in the demo or development conversations and do match test conversations. This raises a contamination concern without establishing intentional leakage. Whoever writes a new baseline after reading that file inherits the problem, which is why there are two rows for the new rules. The difference measures sensitivity. Neither row bounds performance on new language.

## Does the more expensive reader help?

[The live evaluation](../reports/claude-v1/README.md) used 50 readings per model. Sonnet and Opus each got all four actions right on 26 of 26 test conversations. Sonnet cost $0.353384 across both partitions and Opus cost $0.743708. This sample gives no reason to pay the Opus premium. Haiku cost $0.0320772 and got 24 conversations fully right. It missed one necessary buyer question despite proposing no invalid plans.

The most useful next test is whether Sonnet retains that advantage on independently authored Vietnamese conversations. The Wilson interval for 26 of 26 is approximately 87–100% even assuming independent conversations. An AI assistant wrote the conversations and the labels, and no native speaker has checked them. The kit chose the four stock situations, so the share of needless questions says nothing about a real shop. Nothing here estimates time or money saved.

## A reply can be genuine and still leave a decision open

“Để chị hỏi nhỏ bên kho cái đã” means the buyer will check with the warehouse first. Sales had asked whether two drops would be acceptable. The buyer has acknowledged that question without granting permission. A parser that treats any response as acceptance can authorize too much. A parser that asks again immediately can waste the buyer’s time. The test of the missing fact is whether either answer would change what the merchant can do.

## What would justify the cost?

A merchant can compare the cost of a clarification, a manual review and an incorrect promise. These events have different consequences. One additional wrong promise could outweigh many skipped messages. A pilot should record reversals, time to resolution and operator overrides alongside token spend. If a cheaper reader meets the same risk threshold in a paired study, start there. If rules meet it, the case for model spending weakens.
