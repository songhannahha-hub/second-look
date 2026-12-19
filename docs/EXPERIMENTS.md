# Reader evaluation

The [protocol](../eval_protocol.md) documents the frozen experiment and later clarifications. Exclusive matches raise a concern without establishing intent, effect size or bounds. Do not tune against held-out messages or labels.

1. Freeze reader, schema, policy, inputs and runtime. Use a separate run directory for every reader. The manifest records hashes. Each conversation is read once, then reused across four situations and three policies. The scorer checks input hashes, one reading per conversation and a complete reader × policy × scenario matrix. Missing and duplicate predictions stop scoring. A failed request must be recorded explicitly and receives no quantity credit, even when the reference quantity is missing. Test comparisons remain aggregate.
2. Score next action, quantity and delivery permission separately. Count wrong proposals among proposed plans, including wrong quantities even when action names match. Report all-four accuracy out of 26. Pair readers by conversation. For uncertainty, resample whole conversations together with all their scenarios. A scenario-level significance test would overstate precision.
3. Inspect only development failures. For example T08 changes a one-trip instruction. SQL keeps a stale restriction. A buyer might be asked again or a feasible order deferred. In T03 the wrong permission yields a different routing choice. Review the actual turns before inferring causes from fields. Of 19 development SQL action mismatches, five proposed a plan. Three passed the independent plan checks but chose a different route. Two used a forbidden warehouse. The gallery shows field differences and the specific plan check for each case.
4. Report errors in the denominator, including refusals, timeouts and budget blocks. A blocked batch cannot establish quality. The dashboard divides recorded spend by conversations with four correct actions. This proxy does not measure completed customer resolutions. Treat missing usage as unknown.
5. Before a stronger claim, commission unseen, independently authored threads. Have two bilingual reviewers label permission, supersession, action and evidence independently. Adjudicate disagreements before freezing. Include corrections, invoice-only language, distinct orders and contractual conflict. Keep that study separate.

## Paid runs remain pending

Obtain separate authorization first. Verify IDs, structured-output support and rates in the [catalog](https://platform.claude.com/docs/en/about-claude/models/overview) and [pricing](https://platform.claude.com/docs/en/about-claude/pricing). The supplied 5.5 IDs and prices are provisional. Update the approved price table if needed. Set a provider-side cap and securely inject the key. Set SECOND_LOOK_MODEL and SECOND_LOOK_CONFIRMED_PRICES to the same checked ID. Never set these on the hosted service.

The official SDK uses one structured request, 4,000 output tokens, a 60-second timeout and zero SDK retries. The local ledger reserves estimated input bytes plus 8,192 tokens of overhead and the output maximum before dispatch. Usage settles the reservation. Missing usage retains it. Duplicate conversation/model/prompt requests are refused across restarts. The $8 cap applies to this persistent checkout only. Byte estimates, unverified rates and separate machines cannot guarantee a provider invoice. Reconcile uncertain calls with provider billing before retrying. Do not delete the ledger to retry. Do not run a paid smoke test on a planned benchmark conversation.

After authorization, use one model per process. Example for the development partition only, with a unique empty output path.

```sh
.venv/bin/python -m experiments.run --split dev --scale mini --reader claude --live --max-requests 24 --out "runs/dev-$SECOND_LOOK_MODEL"
.venv/bin/python -m scoring.score "runs/dev-$SECOND_LOOK_MODEL" --errors
```

Only proceed to a 26-request test after freezing and checking remaining budget. Omit --errors. The scorer's --publish writes local aggregate reports for the dashboard. It does not deploy anything. Preserve manifests alongside scores and compare served IDs in traces. Prefer the least expensive reader meeting an agreed wrong-proposal threshold, including rules if they win.
