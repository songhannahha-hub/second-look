# Round 4B verification

Base 797167d6a5b890174ad6bc1c7823f7e5f2945df5. Python 3.12, pinned dependencies. No paid inference, deployment, frontend integration or changes to frozen data.

| Check | Local result | Scope |
|---|---|---|
| make kit-checks | Passed | Mini integrity and existing SQL baseline with oracle inputs. Action matches 8/8 demo, 77/96 dev, 83/104 test |
| make test | 208 passed, 1 skipped | Original 177 passing checks plus 31 new checks. Optional full inventory absent from the checkout |
| Structured engine | 20 prior commerce tests plus 1 new distinct-product approval test | Cotton and linen, joint allocation, exact 1,650,000 VND, approved order flagged for review after stock change |
| Offline intelligence | 30 checks including SDK transport mocks, scripted outputs, negative and service tests | No natural-language accuracy measurement |
| Legacy browser | 48 checks passed, widths 320 to 1440 | Existing rules UI only |
| Development runner | Dry run of 12 cases and six private turns, zero calls. Mock execution tested | Live interpretation, language quality, grounding and tool selection remain unmeasured |
| Optional regenerated full snapshot | Capacity parity passed, frozen integrity failed in disposable checkout | See diagnosis below |

## Development regressions

[Prototype inputs](../../audit/commerce/prototype.json) and [typed tests](../../tests/test_intelligence.py) stay separate from the unchanged 32 product scenarios and 25 engineering probes. No 28/32 or 32/32 claim. Do not reuse development inputs in the independent evaluation.

- P01–P05 check doubling, distributed changes, preserving color while resizing and replacement from group arithmetic. The reducer derives amounts from supported operands. A negative or impossible change fails as a unit.
- P06–P08 isolate prior-order facts and exchanges. The wait instruction remains recorded in the proposal with review required. No transfer is applied.
- P09–P12 distinguish wholesale and single-unit prices, keep unknown deposit and customization terms open and replace the earlier soft timing preference with an after-Friday requirement. Prior readings remain available. Hard requirements survive.
- Four private turns simulate 9 black and 6 white, replace the transfer to produce 10 black and 5 white, recover the same 1,575,000 VND goods price and produce a Vietnamese draft. The real order stays 7 and 8. The tests check actual context passed to the provider, unchanged workspace and stale-reference rejection. Navy is absent from the synthetic catalog. Blue L is stocked. Two verified city trips at shop expense leave 1,515,000 VND before goods and other costs. Profit is unknown.

These tests inject model decisions. They establish how the API uses them. They cannot establish that a model will choose the right operation, associate a pronoun, recognize negation, select the correct prior option or write an appropriate reply. Evidence checks establish text origin, not the truth of a proposed interpretation. Evaluate unfamiliar bilingual conversations with human reviewers before any pilot. Treat fabricated consent, unsupported promises, condition bypass and unsafe mutation as blockers regardless of averages.

## Full inventory checksum

Run `.venv/bin/python scripts/check_reservation_order.py /path/to/disposable/full` on the optional generated directory. The script checks the hashes of orders, lines and components against reports/supplied_files.sha256 and repeats the generator's original unordered reservations join with DuckDB 2.0.1 and two threads. It writes only temporary parquet copies. Row order is nondeterministic and a bounded run may need repeating.

| reservations.parquet | SHA-256 |
|---|---|
| Frozen hash reproduced by one join execution | 03fe809fc98a98ecf59f9f58d91f0c42d7edbdbfc683112789a0cbcea9a8575b |
| Regenerated snapshot | 7e2c4392943a1cf16656f94ae2c1ea747831cbaee02068577fd3d718c1cbd4d8 |

The two files differed at 201,412 line/SKU positions. A bidirectional EXCEPT ALL found zero changed rows across 320,004 reservations, retaining duplicate counts. Updating only the digest in an in-memory copy of the generated manifest reproduced the original manifest hash. Identical input files, engine and serialization produced multiple byte orders. The cause is the parallel join's unspecified output order. No checksum expectation or supplied artifact was replaced. Byte verification still rejects that generated snapshot. The new order engine uses its synthetic shop and does not depend on these parquet files.
