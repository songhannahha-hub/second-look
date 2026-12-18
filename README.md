# Second Look

When a customer hasn't answered, is the question even worth asking? Second Look reads a Vietnamese wholesale order chat, checks stock at two hubs, and works out whether the missing answer would change anything.

![The order desk asking the buyer about two deliveries](docs/img/ask.png)

Everything is synthetic. It runs on your machine, contacts nobody, and needs no API key.

## Run it

Needs Python 3.11 or newer.

```bash
make setup     # .venv with pinned versions
make demo      # http://127.0.0.1:8000
```

Without `make`: `python3 -m venv .venv`, `.venv/bin/pip install -r requirements-app.txt`, `.venv/bin/python -m secondlook serve`.

**First minute.** A buyer wants 120 packs and hasn't said whether two deliveries are fine. Switch the transfer from *Confirmed* to *Not yet known* to *No*, then hold 20 units. The conversation never changes, and the right next step changes four times. Then click *Sales claims approval*. Nothing happens, because sales can't agree on a buyer's behalf.

## What has been found so far

Scored on 26 test conversations, each in four stock situations (104 scenarios, 26 independent samples).

| Who reads the chat | Right next step | Wrong commitments |
|---|---:|---:|
| Supplied SQL rules | 83/104 | 6 |
| New turn-aware rules | 90/104 | 4 |
| New rules without phrases leaked from test | 75/104 | 6 |
| **Claude** | **not run** | **not run** |

- **Skipping pointless questions is the policy's work, not a model's.** With perfect reading, asking whenever permission is missing sends 22 needless questions. Checking first sends none, and still asks all 10 that matter.
- **Perfect on examples meant little.** The new rules scored 96/96 on the conversations used to write them.
- **The supplied SQL baseline had seen the test set.** 11 of its 32 phrase rules match only test conversations.

Read [the technical note](docs/TECHNICAL_NOTE.md) for the full table and its limits, and [the protocol](eval_protocol.md) for how it was scored. Reproduce with `make eval`.

## How it works

```
chat ─► reader ─► evidence checks ─► try every possible answer ─► one next step ─► your approval ─► local hold
        SQL, rules                    against stock and transfers
        or Claude
```

The reader is the only part that can be a model. It returns fields with exact quotes and never sees stock. Ordinary code does the rest. An approval covers one exact conversation, stock position and plan, and any change voids it. See [architecture and decisions](docs/DECISIONS.md).

Stock comes from four tables: variants, components, stock and reservations. The kit's 15 million rows are mostly order history, which no decision here needs.

## Try Claude (paid, off by default)

```bash
export ANTHROPIC_API_KEY=...            # never commit it
make live-smoke                         # explains the cost, sends nothing
make live-smoke SPEND=--yes-spend       # one request
SECOND_LOOK_LIVE=1 make demo            # adds Claude to the page, 5 requests at most
```

One request is capped at 4,000 output tokens, about $0.08 at [Claude Opus 5.5 prices](https://platform.claude.com/docs/en/about-claude/pricing) read on 2026-12-19, plus a little input. Set `SECOND_LOOK_MODEL` to use another model. If a call fails, the app says so and never shows rules in its place.

## Check it

| Command | Does |
|---|---|
| `make test` | 133 offline tests, including a race for the last packs and 3,900 policy combinations |
| `make mutants` | Breaks the code 11 ways and checks that the tests notice |
| `make kit-checks` | The kit's own integrity checks and baseline |
| `python -m secondlook review --file chat.json --transfer closed` | Your own conversation |

## Known limits

- A real quote can still be misread. The checks stop invented quotes and borrowed authority, not misunderstandings. One test documents this.
- Labels and conversations were written by an AI assistant and have not been checked by a native speaker.
- Approvals are strict: any new message or stock change voids them, even a harmless one.
- One product type, two hubs, one fictional policy. Not ready for real orders. See the [pilot recommendation](docs/PILOT.md).

## Who did what

The dataset, policy and SQL baseline came with the kit ([original README](docs/KIT_README.md)). Claude Code wrote the application, tests and documents from a written brief. *Author: describe here what you decided, checked and changed yourself.*

More: [demo script](docs/DEMO_SCRIPT.md) · [learning guide](docs/LEARNING_GUIDE.md) · [roadmap](ROADMAP.md) · [progress](PROGRESS.md)
