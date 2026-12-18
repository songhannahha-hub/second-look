---
name: second-look
description: Work out the next step for a synthetic Vietnamese order conversation, and whether asking the buyer a question would change anything. Use when asked to review an order thread, test a transfer or stock-hold change, or explain why a customer question does or does not matter.
argument-hint: "[thread id or JSON file] [confirmed|pending|closed] [hold]"
allowed-tools: Bash(.venv/bin/python -m secondlook review *) Bash(.venv/bin/python -m secondlook four *)
---

Run the project's own command line and report what it returns. Do not work out the answer yourself.

- One situation: `.venv/bin/python -m secondlook review T02 --transfer closed --hold 20 --json`
- All four standard situations: `.venv/bin/python -m secondlook four T02`
- A conversation of the user's: write `{"card": {"style": "LB-0000", "size": "M"}, "messages": [{"id": "m1", "role": "buyer", "text": "..."}]}` to a file and pass `--file`. Roles are `buyer`, `sales`, `signed_po`, `warehouse`, `other_order`.

Report, in this order: the next step, why, who acts, the quoted words it rests on, and the drafted message if there is one. If `unresolved` is not empty or `evidence_issues` lists a problem, say so before anything else.

Limits
- Example ids are T01 to T26. Do not open `cases/test.jsonl`, `cases/threads.jsonl`, `CONVERSATIONS.md`, `eval/` or any `grader_only.csv`: reading them spoils the test set.
- This reads the chat with rules, not with you. If your own reading differs, say so as a separate comment and do not override the result.
- It never contacts a buyer, and neither should you. `live-smoke` costs money and needs the user's explicit yes.

This file is loaded by Claude Code in this folder. The application's API prompt is separate, in `secondlook/extract/claude.py`, and the API never reads this file.
