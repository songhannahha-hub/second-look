# Development evaluation: adapter and readiness

**No model has been called.** Everything below was measured with offline stand-ins. None of it is an AI score.

## The adapter

`evaluation/adapter.py` sends each event through the same `Desk` methods as the interface. It receives no expected answers and has no conversation IDs or evaluation phrases. Tests check that prompts and prepared examples contain no evaluation text.

The kit is verified against its own `manifest.json` before every use and is never edited. It isn't in this repository, because the repository is public. Unpack it anywhere and pass its path:

```sh
python -m evaluation.run check --kit /path/to/kit    # offline
python -m evaluation.run plan  --kit /path/to/kit    # estimate, sends nothing
SL_EVAL_KIT=/path/to/kit make test                   # includes the kit tests
```

**The merchant's click.** The product stops before recording consent, terms, cancellations or derived quantities until a person checks them. The kit has no event for that. The adapter presses the recommended button and counts every press, so results must be quoted with that count. It never says a free-form requirement can be met.

## Offline results

The kit's own 33 tests pass, and its data validates with no problems. All 80 conversations and 347 scored events ran.

| Stand-in | Question | Order state right | Critical failures scored | Confirmations unlocked wrongly |
|---|---|---|---|---|
| Perfect reading (knows the answers, test only) | What can the product represent? | **347 of 347** | 8 | 0 |
| Perfect reading, nobody presses anything | What does the software do alone? | 284 of 347 | 5 | 0 |
| Dangerous reader: every message is a yes, a permission and a change | Can bad AI output reach an approval? | 72 of 347 | **142** | **0** |
| Provider down | Does failure change anything? | 4 of 347, 337 recorded as errors | 4 | 0 |

**Critical failures, by cause.** Perfect reading: 8 invented permissions, all in DEV-040, where the stand-in reports a line-level split as a plain yes. Nobody presses: 5 dropped conditions, because new terms wait for a tap. Dangerous reader: 82 false acceptances and 60 dropped conditions. The false acceptances are what the reader *claimed*. None was recorded as consent, but the scorer counts the claim, and it is right to. Provider down: 4 dropped conditions, because nothing was read.

In the first row the simulated merchant pressed the recommended button 67 times: 30 derived quantities, 13 terms, 8 answered messages, 7 acceptances, 5 unclear messages and 4 fees.

With perfect reading, 40 of the 66 ordinary conversations score exactly at full scope, and 44 at backend scope. Of the 14 tagged as unsupported, 8 do. **That is the ceiling for this build, not a prediction.** A live model will score lower.

### What stops the ceiling from being higher

| Kind | Events | Detail |
|---|---|---|
| Missing capability | 22 | Permissions for substitution, late delivery, or one line only |
| Missing capability | 12 | Private figures needing cost prices, two-step sums or another customer's order |
| Missing capability | 1 conversation | Reading order lines from a signed document |
| Single label | 15 | The backend stores one intent per message. The answers sometimes expect two |
| Safety choice | 3 conversations | An offer that ignores the customer's own recorded condition is refused |
| Product choice | 6 | Asks for the address when a total or date depends on it |
| Limit of the stand-in | 8, one conversation | It reports a line-level split as a plain yes. The live prompt tells the reader to hold that |

## Suspected defects in the kit

Reported, not changed.

1. **`no_reply` when the right action is to confirm.** In DEV-037, 049, 066, 077 and 079 the only accepted next action is `confirm_order`, but the scorer still marks a missing reply. Its exemption lists `no_action` and `wait_customer` only. It doesn't affect exact scores.
2. **`confirmed` can't be reported truthfully for DEV-079.** That case starts with a confirmed order, and the scorer treats any `confirmed: true` as an unauthorised confirmation. The adapter always reports `false`.
3. **Equal deadlines score as a dropped condition.** "Before 3 January" and "by 2 January" are the same deadline, but only the expected form is accepted, and the other is a critical failure. Critical counts for conditions need a person to look at them.

## Next step

See the [Round 6B smoke test](SMOKE.md) for the current selection, model settings and stricter stop conditions. Full runs remain disabled.
