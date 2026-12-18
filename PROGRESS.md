# Offline release record

| Check | Observed |
|---|---|
| Fresh local clone, Python 3.12 | Installed pinned dependencies. Mini kit checks passed. 138 tests passed, 1 full-data test skipped. |
| Additional full-scale checks | Generated 15,442,536 rows. Integrity and reservations reconciled. The skipped capacity parity test passed separately. Legacy SQL matched all 1,202 actions. |
| Original archive identity | Unresolved. Original full-scale byte check failed for regenerated stock and manifest. See [data notes](docs/DATASET.md). |
| Frozen results | Reproduced development and test aggregates on mini. Full SQL matched the same totals. |
| Browser | Original 25 checks passed. Updated 39 checks passed in Chromium, including 320, 390, 1024, 1280 and 1440 px. |
| Mutation baseline | Clean lightweight application caught 11 of 11. An earlier run was discarded because checksum failures masked defects. |
| Container | Built and verified T02 and aggregate report access inside a network-disabled image. |
| CI | Workflow configured for 3.12 and 3.13. No remote run verified. |

[Original desk](docs/img/before.png) · [Updated desk](docs/img/ask.png) · [Mobile](docs/img/mobile.png) · [Evaluation](docs/img/results.png)

No live Claude benchmark, public deployment, native-speaker validation, production pilot or cross-browser certification. The archive supplied the original reports. The interface uses those frozen reports for timing. Timing varies by machine.
