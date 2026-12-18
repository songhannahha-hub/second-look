# Contributing

Run make setup, make kit-checks and make test. Use the demo and development partitions for debugging. Do not inspect test text, labels or annotated source when designing readers. Keep frozen artifacts intact. Record behavior changes under a new version and evaluate new hypotheses on independent data.

Before claiming mutation coverage, make sure the original suite passes and inspect which test catches each mutation. For interface changes, run the browser checks against an isolated local sandbox. The script resets state and saves screenshots. Never include real orders, personal data, local databases, credentials or run traces in a contribution.
