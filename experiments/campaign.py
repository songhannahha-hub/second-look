"""One Actions campaign. Keep predictions on the runner, publish only aggregates."""
from __future__ import annotations

import argparse
import json
import os
import sqlite3
import time
from collections import Counter
from contextlib import closing
from pathlib import Path

import anthropic

from experiments import run
from secondlook.capacity import ROOT
from secondlook.extract.claude import ClaudeExtractor, ModelProblem, allowance
from secondlook.spend import LIMIT, BudgetExceeded

MODELS = ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5")
SPLITS = {"dev": 24, "test": 26}
CEILING = sum(allowance(m) for m in MODELS) * sum(SPLITS.values())
RUNS = ROOT / "runs/claude-v1"
LEDGER = ROOT / ".local/spend.sqlite"
REPORT = ROOT / "reports/claude-v1"


def check() -> None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        raise SystemExit("Missing repository secret.")
    if LEDGER.exists() or RUNS.exists() or REPORT.exists() or CEILING > LIMIT or CEILING != 7_472_500:
        raise SystemExit("Expected a fresh runner and the original campaign allowances.")
    for model in MODELS:
        ClaudeExtractor(model=model, max_requests=0, campaign=True).check_access()
        print(f"::notice::Verified {model} access and capabilities.", flush=True)


class Batch:
    """Finish the prediction matrix on a stop without sending more requests."""

    def __init__(self, reader: ClaudeExtractor):
        self.reader = reader
        self.manifest = reader.manifest
        self.stop = None
        self.next_call = 0.0

    def __call__(self, thread):
        if self.stop:
            raise BudgetExceeded("Campaign stopped.")
        time.sleep(max(0, self.next_call - time.monotonic()))
        self.next_call = time.monotonic() + 4
        try:
            return self.reader(thread)
        except BudgetExceeded:
            self.stop = "budget_or_input_guard"
            raise
        except anthropic.APIError as exc:
            self.stop = f"count_error_{getattr(exc, 'status_code', None)}"
            raise BudgetExceeded("Could not verify input count.") from None
        except ModelProblem as exc:
            if exc.kind in {"api_error", "unverified_usage", "timeout"}:
                self.stop = exc.kind
                if exc.trace.get("status"):
                    self.stop += f"_{exc.trace['status']}"
            raise


def generate() -> None:
    if os.getenv("GITHUB_ACTIONS") != "true" or os.getenv("GITHUB_RUN_ATTEMPT") != "1":
        raise SystemExit("Only the first Actions attempt is allowed.")
    check()
    RUNS.mkdir(parents=True)
    for model in MODELS:
        os.environ["SECOND_LOOK_CONFIRMED_PRICES"] = model
        for split, count in SPLITS.items():
            out = RUNS / f"{split}-{model}"
            reader = ClaudeExtractor(model=model, max_requests=count, trace_dir=out / "traces", campaign=True)
            batch = Batch(reader)
            run.main(["--reader", "claude", "--split", split, "--scale", "mini", "--out", str(out),
                      "--live", "--max-requests", str(count)], reader=batch)
            if batch.stop or reader.requests != count:
                (out / "stop").write_text(batch.stop or "unexpected_count")
                raise SystemExit("Campaign halted. Retaining earlier results.")
            (out / "complete").touch()
            print(f"::notice::{model} {split} completed with {count} responses.", flush=True)


def publish() -> None:
    # This process receives no provider credentials. Never export traces, request
    # IDs, predictions, exception bodies or conversation-level results.
    from scoring import score

    REPORT.mkdir(parents=True, exist_ok=False)
    records = []
    ids = set()
    reserved = charged = unresolved = requests = 0
    if LEDGER.exists():
        with closing(sqlite3.connect(LEDGER)) as db:
            requests, reserved, charged, unresolved = db.execute(
                "SELECT count(*),coalesce(sum(estimate),0),coalesce(sum(actual),0),"
                "coalesce(sum(CASE WHEN actual IS NULL THEN estimate ELSE 0 END),0) FROM spend"
            ).fetchone()
    for model in MODELS:
        for split, count in SPLITS.items():
            out = RUNS / f"{split}-{model}"
            if not out.exists():
                continue
            traces = [json.loads(p.read_text()) for p in (out / "traces").glob("*.json")]
            served = [t for t in traces if t.get("request_id")]
            for t in served:
                if t["served_model"] != model or t["request_id"] in ids:
                    raise ValueError("Model mismatch or duplicate response.")
                ids.add(t["request_id"])
            complete = (out / "complete").exists()
            if complete and (len(traces) != count or len(served) != count or
                             len({t["conversation"] for t in served}) != count):
                raise ValueError("Incomplete model evidence.")
            record = dict(model=model, split=split, planned=count, attempted=len(traces),
                          served=len(served), outcomes=Counter(t["outcome"] for t in traces),
                          input_tokens=sum(t["input_tokens"] for t in served),
                          output_tokens=sum(t["output_tokens"] for t in served),
                          known_usd=round(sum(t["usd"] for t in served), 8), complete=complete)
            records.append(record)
            if complete:
                score.main([str(out), "--publish"])
            elif (out / "stop").exists():
                record["stop"] = (out / "stop").read_text()
                if served:
                    score.main([str(out)])
                    # Unattempted conversations receive no credit. Keep this
                    # lower bound separate from dashboard comparisons.
                    for name in ("manifest.json", "scores.json"):
                        (REPORT / ("partial-" + name)).write_bytes((out / name).read_bytes())
    finished = len(records) == len(MODELS) * len(SPLITS) and all(r["complete"] for r in records)
    summary = dict(source=os.environ["GITHUB_SHA"], run_id=os.environ["GITHUB_RUN_ID"],
                   complete=finished, limit_micro_usd=LIMIT, planned_micro_usd=CEILING,
                   reservations=requests, reserved_micro_usd=reserved,
                   usage_rounded_up_micro_usd=charged, unresolved_micro_usd=unresolved, batches=records)
    if (RUNS / "failure").exists():
        summary["failure"] = (RUNS / "failure").read_text()
    (REPORT / "summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    if reserved > CEILING or charged + unresolved > reserved or requests != sum(r["attempted"] for r in records):
        raise ValueError("Reservation reconciliation failed.")
    if not finished:
        raise SystemExit("Incomplete campaign. No retries.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("generate", "publish"))
    args = parser.parse_args()
    if args.action == "publish":
        publish()
        return
    try:
        generate()
        return
    except anthropic.APIError as exc:
        reason = f"Access check failed, HTTP {getattr(exc, 'status_code', None)}."
    except BudgetExceeded:
        reason = "Model capabilities not verified."
    except SystemExit:
        reason = "Missing secret." if not os.getenv("ANTHROPIC_API_KEY") else "Campaign stopped by guard."
    except Exception:
        reason = "Stopped for an unexpected error. Provider details withheld."
    RUNS.mkdir(parents=True, exist_ok=True)
    (RUNS / "failure").write_text(reason)
    raise SystemExit(reason)


if __name__ == "__main__":
    main()
