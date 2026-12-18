# SQL solved my first benchmark. Which customer questions still need judgment?

The first version of this project asked a model to read single inventory requests. A SQL script then matched all 1,202 of them. The messages came from templates, and once you have seen a template you can write a pattern for it. The benchmark was measuring template recall.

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
| Same rules, leaked phrases removed | only if it matters | 75/104 | 5 | 6 of 33 plans |
| Answer key | whenever permission is missing | 82/104 | 22 | 0 of 23 plans |
| Answer key | only if hub 1 is short | 86/104 | 18 | 0 of 27 plans |
| Answer key | only if it matters | 104/104 | 0 | 0 of 33 plans |

**The saved questions come from the policy, not from a model.** With perfect reading, checking whether the answer matters removes all 22 needless questions and keeps all 10 necessary ones. The same policy took the rules reader from 26 needless questions to 1.

**Rules do not travel well.** The new rules scored 96/96 on the conversations used to write them, then 90/104 on test, or 75/104 without phrases their author could have picked up indirectly. Compared with the supplied SQL by conversation, they were better on 4, worse on 2 and the same on 20. That is not a convincing win.

**The remaining errors are the expensive kind.** Rules proposed 4 wrong commitments, all wrong quantities. The evidence checks missed them, because the quotes were real and the numbers were in the text.

## Contamination, and what it does to the table

The supplied SQL has 32 phrase rules. Eleven of them match nothing in the demo or development conversations and do match test conversations. Its test score is therefore flattering. Whoever writes a new baseline after reading that file inherits the problem, which is why there are two rows for the new rules. The honest figure lies between them.

## What is not known

**Claude has not been run.** The reader is built, its request format is tested against a fake server, and no accuracy claim is made. The rules leave 4 to 9 of 26 conversations not fully right, so there is room for a better reader. There is also room for a worse one.

A useful result either way would be specific: which conversations the model reads that rules cannot, whether its mistakes are wrong commitments or harmless extra reviews, and what each reading costs.

Other limits: an AI assistant wrote the conversations and the labels, and no native speaker has checked them. The kit chose the four stock situations, so the share of needless questions says nothing about a real shop. Nothing here estimates time or money saved.
