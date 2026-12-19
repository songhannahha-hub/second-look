# Pilot recommendation

**Keep customer messages and stock commitments under human control.** First compare Sonnet with Haiku and rules on newly written, independently labeled conversations. On the [synthetic benchmark](../reports/claude-v1/README.md), Sonnet matched Opus at less than half the cost. A shadow trial would need separate consent, a data-handling review and a budget.

**What a first trial would be.** For two weeks, one order desk works as usual. The tool reads the same conversations afterwards and records what it would have done. Nobody acts on it. At the end, compare three things: questions staff asked that could not have changed the outcome, questions the tool would have skipped that turned out to matter, and orders where the tool would have promised the wrong thing.

| | |
|---|---|
| In scope | One product line, orders that need stock from two sites, one language |
| Out of scope | Sending messages, reserving stock, changing signed orders, custom color mixes, price |
| Needs from the business | A live transfer status someone owns, stock holds that are up to date, written rules on who can agree to split deliveries |
| Cost known today | Rules have no API fee. In 50 synthetic readings Sonnet cost $0.353384 at catalog rates. Production volume and cost remain unknown. |
| Who can stop it | The order desk lead, at any time, by switching it off. It holds nothing that needs reversing |

**Stop the trial if** it would have promised stock that did not exist, treated a colleague's remark as the buyer's consent, or skipped a question staff say was necessary, even once without a clear and fixable cause.

**Move on to suggestions shown to staff if** there are no wrong commitments in at least 50 real two-site orders, and a Vietnamese-speaking lead agrees with the reading in a blind sample. Both thresholds are proposals for the business to set.

**What could make this pointless**
- Staff rarely ask needless questions, or customers don't mind them.
- The transfer status is usually wrong. The decision depends on it more than on the chat.
- Customers agree to split deliveries by phone, so the chat never holds the answer.
- Asking early is good service here, because it lets the buyer plan.

**Questions to ask an operator before building more**
1. Tell me about the last order that needed stock from two places. What did you do first?
2. When did you last ask a customer something and then not need the answer?
3. Who decides that a transfer will arrive in time, and how do you find out?
4. Has anyone promised something because a colleague said the customer was fine with it?
5. Show me the conversation and tell me what you would do, before I show you what the tool says.
