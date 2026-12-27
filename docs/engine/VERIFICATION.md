# Second Look v1 · verification and release limits

Tested locally using Python 3.12, pinned application requirements and synthetic inputs. No live model calls, customer messaging or deployment.

| Check | Observed result |
|---|---|
| make setup and make kit-checks | Passed. Mini integrity and policy consistency passed. Original SQL actions matched 8/8 demo, 77/96 dev and 83/104 test. |
| make test, standard checkout | **177 passed, 1 skipped** in 57.06 s. The skip is the optional full inventory comparison. |
| Existing tests alone | 157 passed, same one skip. No existing test changed. |
| .venv/bin/python -m pytest tests/test_commerce.py | **20 passed**. Includes fixture inventory checks, structured reductions, property-based conservation, API transitions, exact offer responses, race tests and replay after restart. |
| scripts/browser_check.py on isolated legacy app | 48 checks passed. This covers only the unchanged frontend. |
| Optional generated full snapshot | At 6c25b19, 175 passed and one failure in a disposable copy. The extra capacity parity test passed. test_supplied_files_are_unchanged rejected regenerated full/reservations.parquet and full/manifest.json because their byte hashes differed from the supplied manifest. The regenerated dataset passed its own integrity checks during discovery. Original full files are absent from Git. No frozen hashes or tests were changed. Obtain the original byte-identical snapshot to verify this configuration. |
| Static checks | Ruff on new Python package and tests, Git whitespace and changed-path checks passed. A credential-pattern scan matched the help-desk URL in the unchanged research bibliography. No credentials identified. |

## What the evidence supports

The [replay](examples/commands.json) is a sequence of 23 **structured** API requests. The test compares nine response checkpoints, including a full approval of 1,605,000 VND backed by 13 current and two incoming units. The Saturday delay invalidates the operational plan. The original confirmed agreement remains visible. In another test two independent orders race for 20 units with demand of 15 each. Only one commits. Retrying with a newer revision cannot oversell.

The 32 product rows and 25 legacy probes remain separate. The previous 19 failures among 25 legacy probes describe the original app. No redesigned language accuracy, reply quality, private assistant performance, end-to-end UI or paid model score was measured. Neither 28/32 nor 32/32 is claimed. See [contract](CONTRACT.md) and [crosswalk](reconciliation.md).

## Boundaries before a pilot

- Local trusted simulation only. A session key isolates a shop but does not authenticate participants. Customer intake, signed PO metadata, sent markers, verified facts and acceptance attestations require trustworthy upstream identity and operator review. The engine checks linkage, not truth or natural-language meaning. Never expose the command interface to a model or untrusted caller.
- The original DuckDB inventory, CLI, rules, comparison workflows and frontend remain independent. The new shop uses an editable synthetic snapshot in SQLite. Each successful command saves a workspace snapshot with its event for exact retries. Whole-session serialization and snapshot growth suit small demonstrations. No data retention service, multi-tenant access control or external inventory sync is included.
- One active order per chat, one warehouse, plain SKUs, one or two delivery slots per option, earliest possible partial allocation, whole-day readiness and arrival dates. No route capacity, hour-level cutoffs, automatic expiry, bundles or optimization over arbitrary split quantities. Business evidence changes conservatively invalidate all shop offers and flag confirmed orders. Reconciliation with real courier and workshop systems remains open.
- After-sales and cancellation requests block fulfillment for human handling. The backend neither executes cancellations or refunds nor releases an existing reservation for those requests. Renegotiation supports explicit date and split alternatives. Fee relief requires a shop grant. Unknown or ambiguous readings need review. Suggestions are unverified records, never authorization.
- Complete Vietnamese numeral and pronoun interpretation, question detection, safe reply generation, translation checks, live model budgeting, independent bilingual evaluation and the new frontend remain separate work. Do not use real chats in this build.
