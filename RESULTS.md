# What SQL actually solved

Old CSV grammar, after parser tuning against visible errors: 1,202/1,202 decisions, including 2 demos. This is a regression check, not a blind trial.

New conversational task, lexical SQL with the same capacity and routing rules on both scales:

| Partition | Threads | Scenarios | Action matches | Quantity matches | Mismatched actionable proposals |
|---|---:|---:|---:|---:|---:|
| Demo | 2 | 8 | 8 | 8 | 0 |
| Dev | 24 | 96 | 77 | 92 | 5 |
| Test | 26 | 104 | 83 | 96 | 10 |

Last column counts an actionable SQL recommendation whose action or quantity differs from the reference across all scenarios in that partition. These are potential mistakes in a simulation. No orders were executed. Quantity matches include null-to-null. The oracle consistency check feeds expected fields to the policy and verifies agreement. It does not establish linguistic accuracy.

One dev failure: in T08 the buyer changes their mind. A keyword rule retains the initial one-trip request. Another, T09, illustrates a source restriction. Compare T02 under four conditions to see how customer questions can disappear when a different constraint binds.

The new SQL parser is a transparent heuristic, not an optimized upper bound. The dataset creator knew the scenarios. Test is a fixed partition, not a secret holdout. Four variants share one message history and are correlated. Never count these as 208 independent conversations, infer market performance or compare percentages across different tasks as a causal finding. Freeze a fresh, independently labeled set for credible generalization claims. Claude has not been evaluated. A simple rules-only win is a legitimate finding.
