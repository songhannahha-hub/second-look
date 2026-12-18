# Roadmap

In order. Each step depends on the one before.

1. **Read the dev set with Claude** (24 paid requests). Fix the prompt on dev only.
2. **Freeze and read test once** (26 paid requests). Publish the result whichever way it goes.
3. **A Vietnamese speaker checks labels**, at least the conversations where readers disagree.
4. **A fresh set of conversations** written by someone who has seen neither the rules nor the prompt, kept outside this repository.
5. **Rules first, Claude when rules are unsure.** `unresolved` already marks those conversations. Worth building only if steps 1 and 2 show Claude reads them better.
6. **Operator interviews**, using the questions in `docs/PILOT.md`.

Considered and left out for now: a tool loop, a direct-decision model baseline, more product types, sending messages, any live system.
