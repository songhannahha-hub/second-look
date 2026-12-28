# Round 6A: recovery and verification

[Round 6B recovery and verification](RECONCILIATION.md) supersedes earlier recovery status.

28 December 2026. Continuation branch `feature/second-look-round6a-integration`, started from `47496625c0c4458c248832b22346032b75802eb9`.

## What was found

| Looked at | Result |
|---|---|
| Every branch and tag | The four known branches were still at their documented commits. The newest implementation was `4749662` |
| Pull requests and the public activity log | No Round 6A push |
| Codex's local worktree | Not reachable from this environment |
| The prototype archive | Not on any branch. GitHub still held the object, and it was fetched by its blob ID. See [the archive record](../design/prototype/README.md) |

**Recovered:** the prototype archive, and all backend work up to Round 4B.

**Not recovered:** every line of Codex's Round 6A code. Its 211-test result can't be reproduced, because three of those tests and the code they covered were never pushed. The baseline here is 208 passed, 1 skipped.

**Reconstructed from its progress report and the design contract:** the React port, server-owned decisions, the walkthrough through the real engine, separate draft revisions, the 375 px fixes, the offline transfer calculator, and accent-folded search. These are new implementations and may differ from Codex's.

## Changes to existing behaviour

| Before | Now | Why |
|---|---|---|
| Any shop update cancelled every open offer and flagged every confirmed order | Only orders whose exact plan no longer holds | A courier answer for one customer reopened everyone else's order |
| Any message after confirming flagged the order | Flagged until read, then restored if nothing material changed | A thank-you ended the approval |
| A free-text message withdrew an *accepted* offer | Only an unanswered one | Answering a question threw the agreement away |
| A quote after a masked address couldn't be located | Offsets map back to the original text | Reading failed for messages with an address |
| Reading, cancelling and after-sales could block an order for good | Each has an explicit, recorded decision | There was no way forward |
| Quantities had to be typed as digits | "Half as many" and similar wait for one tap | Ordinary requests were refused |

The first three narrow an invalidation rule, so they were tested from both sides. An approval still ends when its own lines, price, dates, stock, fees or conditions change.

## Found before any live run

Two faults would have made live mode fail, and no earlier test could show them because every provider was scripted:

1. Current Sonnet models always think. The adapter accepted only a single text block and allowed 2,400 output tokens, so replies would have been rejected or cut off.
2. The reader's schema had 31 optional fields. The documented limit is 24 per request.

Both are fixed and covered with a mocked transport. **Whether the API accepts the final schema can only be proven by a live call.** That is the first step of the [readiness plan](../evaluation/READINESS.md).

## Results

| Check | Result |
|---|---|
| Full Python suite with the evaluation kit | 283 passed, 1 skipped (the optional full inventory, as before) |
| Existing tests | All 208 still pass. None was edited |
| Frozen data and SQL baseline | Unchanged |
| Desk in Chromium | 90 checks passed |
| Original desk in Chromium | 48 checks passed |

The browser suite covers the whole story at 1440 and 375 px, widths from 320 to 1440, reload, drafts across customers and windows, long messages and six-line orders, search, conditions, a signed order, and scripted slow, broken, refused, cancelled and disconnected calls. The scripted provider's output is not an AI result.

Faults it caught that unit tests had not: a page crash when opening a line, a quantity box with zero width, a stale confirmation in the hand-reading form, text running off the panel, and a missing Undo on added items.

## Screens

| | |
|---|---|
| ![First open](../img/desk/desktop-01-first-open.png) | ![A change stitched to the order](../img/desk/desktop-02-change.png) |
| ![Checking consent](../img/desk/desktop-05-check-consent.png) | ![Final terms](../img/desk/desktop-06-final-terms.png) |
| ![Reopened after a delay](../img/desk/desktop-09-reopened.png) | ![Private calculator](../img/desk/desktop-12-private-calculator.png) |

Phone, 375 px: [first open](../img/desk/phone-375-01-first-open.png) · [change](../img/desk/phone-375-02-change.png) · [consent](../img/desk/phone-375-05-check-consent.png) · [ready](../img/desk/phone-375-07-ready.png) · [private help](../img/desk/phone-375-10-private.png). [All screens](../img/desk).
