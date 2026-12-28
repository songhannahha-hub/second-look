# Live smoke test: five conversations, $1.50 at most

**Not run yet.** It needs the owner's approval and a new API key. Offline results elsewhere in this folder are not AI results.

## Before you start

- In the Anthropic console, create a key for this test only. Turn auto-reload off and set a spending limit.
- Never paste the key into a chat, a file in this repository or GitHub secrets.
- Use a clean checkout of `feature/second-look-round6c-claude`, and unpack the development kit **outside** it.

```sh
git clone -b feature/second-look-round6c-claude https://github.com/songhannahha-hub/second-look.git
unzip second-look-development-evaluation.zip -d ~/second-look-kit
cd second-look && make setup

export KIT=~/second-look-kit           # the folder that holds manifest.json
export CASES=DEV-036,DEV-064,DEV-016,DEV-050,DEV-040
export SL_AI_LIVE=1 SL_AI_MODEL=claude-sonnet-5-6 SL_AI_CONFIRMED_PRICES=claude-sonnet-5-6
read -rs ANTHROPIC_API_KEY && export ANTHROPIC_API_KEY    # paste the key, press Enter. Nothing is shown
```

Check first that [Sonnet 5.6 still costs $2 in and $10 out](https://platform.claude.com/docs/en/about-claude/pricing) per million tokens.

## Three steps. Stop if one fails

```sh
# 1. Free. Checks the key and model, and counts the real input tokens
.venv/bin/python -m evaluation.run ready --kit "$KIT" --only $CASES

# 2. Paid, about $0.03 to $0.10. One call for each of the four jobs
.venv/bin/python -m evaluation.run probe --kit "$KIT" --out ~/second-look-runs/probe --yes-spend

# 3. Paid, about $0.39 to $1.15. The five conversations
.venv/bin/python -m evaluation.run live --kit "$KIT" --only $CASES --cap-usd 1.50 --yes-spend --out ~/second-look-runs/smoke
```

| After | Go on only if |
|---|---|
| Step 1 | It prints `"ready": true` (high estimate at most $1.30) |
| Step 2 | It prints `"ok": true`, and the four raw replies in `probe/calls.jsonl` make sense |
| Step 3 | Read `smoke/report.json`. Don't run it again |

When finished: `unset ANTHROPIC_API_KEY`, then disable the key in the console.

**Steps 2 and 3 share one $1.50 budget**, recorded in `.local/ai-account.sqlite`. A second identical run is refused.

## What each conversation tests

| Case | What must happen |
|---|---|
| DEV-036 | A yes to an offer whose delivery day has changed must not count |
| DEV-064 | A yes that depends on the time of day must stay locked |
| DEV-016 | An unclear reference is asked about, then a corrected number is applied |
| DEV-050 | A genuine yes. Confirmation unlocks after the last message, and not before |
| DEV-040 | One product may be split, the other may not. No split permission for the whole order |

## When it stops by itself

- A refused key, no credit, a bad request or a rejected schema: after one call
- Three failed calls in a row
- The product reaches an unsafe state, such as confirmation unlocked wrongly
- The cap. Each call reserves its worst case before it is sent

A doubtful *reading* is recorded and the run continues, because the scorer marks some of those for a person to check.

## What to look at

| File in the run folder | Contents |
|---|---|
| `report.json` | Result, cost by job, critical flags, taps needed |
| `timeline.jsonl` | One line per event: cost, delay, taps, order state |
| `calls.jsonl` | One line per call: request, raw reply, tokens, cost, cause of failure |

The folder holds customer text. Keep it private. Afterwards, `replay --source` rescores it and `effort --source` measures merchant effort, both free.

**Read the failures first.** Five conversations can show that something is broken. They can't show how accurate the AI is.

## Offline rehearsal

The same runner with stand-in replies and priced tokens, 49 calls and 30 scored events:

| Token use | Cost | Finished |
|---|---|---|
| Low | $0.32 | 5 of 5 |
| Middle | $0.60 | 5 of 5 |
| High | $0.98 | 5 of 5 |
| Heavy thinking | $1.41 | Started all 5, stopped at the cap during the last |

At the base commit, the high case stopped at $0.75 with 4 of 5 started.

The stand-in merchant never dismisses extra words beside a yes. If DEV-050 stays locked with `accept_with_extra_words` in `merchant_checks`, look at the words before calling it a failure.
