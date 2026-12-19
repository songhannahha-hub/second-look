"""Produce frozen predictions. Reads inputs only; never opens an answer file.

    python -m experiments.run --split dev
    python -m experiments.run --split test
    python -m experiments.run --split dev --reader claude --live --max-requests 24

Predictions are scored afterwards by a separate process: python -m scoring.score RUN_DIR
"""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import platform
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import duckdb

from secondlook import POLICY_VERSION
from secondlook.capacity import ROOT, Inventory
from secondlook.domain import Extraction, OrderThread, Situation, digest
from secondlook.extract import rules, sql_baseline
from secondlook.service import review

POLICIES = ("ask_if_missing", "ask_if_short", "outcome_aware")

# Every phrase the audit flags as test-only, removed from the rules' patterns.
LEAKED = [
    ("TRIP", "|xe|phat", ""), ("INQUIRY", r"|\bxin (?:bao )?gia\b", ""), ("HUB1", r"(?:so\s*)?", ""),
    ("PO_ONE", r"|\bno (?:partial|split)|\bpartials?\b.*\b(?:prohibited|not (?:allowed|permitted|accepted))\b", ""),
    ("MANY", r"|\bpartial (?:deliver\w+|shipments?) (?:is |are )?(?:ok|fine|allowed|accepted)\b", ""),
    ("MANY", "(?:giao|gui|nhan|di)", "(?:giao|nhan|di)"), ("MANY", r"(?:sau|giao not|gui sau)", "(?:sau|giao not)"),
]  # fmt: skip


def rules_without_leaks():
    """A second copy of the rules module with the leaked phrases cut out."""
    src = Path(rules.__file__).read_text(encoding="utf-8")
    for name, old, new in LEAKED:
        start = src.index(f"\n{name} = ")
        end = src.index("\n\n", start) if name == "TRIP" else min(i for i in (src.find("\n" + n, start + 1) for n in ("PACKS", "ONE =", "MANY =", "SPLIT_WORD", "ELSEWHERE", "COMMIT", "PO_MANY", "# Sentences")) if i > 0)
        block = src[start:end]
        if old not in block:
            raise RuntimeError(f"leaked phrase not found in {name}: the rules changed, so update this list")
        src = src[:start] + block.replace(old, new) + src[end:]
    spec = importlib.util.spec_from_loader("secondlook.extract._rules_without_leaks", loader=None)
    mod = importlib.util.module_from_spec(spec)
    mod.__package__ = "secondlook.extract"
    sys.modules[spec.name] = mod
    exec(compile(src, "rules_without_leaks", "exec"), mod.__dict__)
    return mod.extract


def main(argv=None, *, reader=None) -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--split", choices=("demo", "dev", "test"), required=True)
    a.add_argument("--reader", choices=("offline", "claude"), default="offline")
    a.add_argument("--scale", choices=("mini", "full"), default="full")
    a.add_argument("--live", action="store_true", help="allow paid API requests")
    a.add_argument("--max-requests", type=int, default=0)
    a.add_argument("--out", type=Path)
    args = a.parse_args(argv)

    out = args.out or ROOT / "runs" / f"{args.split}-{args.reader}"
    if out.exists():
        raise SystemExit(f"{out} exists. Runs are never overwritten; choose another --out.")

    cases = [json.loads(x) for x in (ROOT / "cases" / f"{args.split}.jsonl").read_text(encoding="utf-8").splitlines()]
    threads = {c["thread"]: OrderThread.model_validate({"card": {"style": c["style"], "size": c["size"]}, "messages": c["turns"]}) for c in cases}

    claude_manifest = None
    if args.reader == "claude":
        if not args.live or args.max_requests < len(threads):
            raise SystemExit(f"This sends {len(threads)} paid requests. Re-run with --live --max-requests {len(threads)}.")
        from secondlook.extract.claude import ClaudeExtractor

        c = reader if reader is not None else ClaudeExtractor(max_requests=args.max_requests, trace_dir=out / "traces")
        claude_manifest = c.manifest()
        readers = {"claude": c}
    else:
        readers = {"sql": sql_baseline.extract, "rules": rules.extract, "rules_no_leaks": rules_without_leaks()}

    out.mkdir(parents=True)
    code = sorted([*(ROOT / "secondlook").rglob("*.py"), Path(__file__), ROOT / "conversation_baseline.sql", ROOT / "route.sql"])
    manifest = {
        "created": datetime.now(UTC).isoformat(timespec="seconds"), "split": args.split, "scale": args.scale,
        "conversations": len(threads), "scenarios": len(cases), "policy": POLICY_VERSION, "policies": POLICIES, "readers": list(readers),
        "code": {str(f.relative_to(ROOT)): _sha(f) for f in code},
        "inputs": {p: _sha(ROOT / p) for p in (f"cases/{args.split}.jsonl", *(f"{args.scale}/{t}.parquet" for t in ("stock", "reservations", "components", "variants")))},
        "python": platform.python_version(), "duckdb": duckdb.__version__, "claude": claude_manifest,
    }  # fmt: skip
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")

    inv = Inventory(args.scale)
    with (out / "readings.jsonl").open("w", encoding="utf-8") as fr, (out / "predictions.jsonl").open("w", encoding="utf-8") as fp:
        for name, read in readers.items():
            got: dict[str, Extraction | str] = {}
            for tid, th in threads.items():
                t0 = time.perf_counter()
                try:
                    got[tid] = read(th)
                except Exception as e:
                    if type(e).__name__ not in {"ModelProblem", "BudgetExceeded"}:
                        raise
                    got[tid] = e.kind  # counted as an error, never dropped or retried
                ms = (time.perf_counter() - t0) * 1000
                g = got[tid]
                body = {"error": g} if isinstance(g, str) else g.model_dump(mode="json")
                fr.write(json.dumps({"reader": name, "thread": tid, "conversation": digest(th), "ms": round(ms, 2), **body}, ensure_ascii=False) + "\n")
            for c in cases:
                g = got[c["thread"]]
                sit = Situation(transfer=c["transfer"], extra_hold_hub2=c["additional_hold_each_color_hub2"])
                for pol in POLICIES:
                    row = {"case_id": c["case_id"], "thread": c["thread"], "reader": name, "policy": pol}
                    if isinstance(g, str):
                        row |= {"action": "model_error", "packs": None, "plan": None, "ms": None}
                    else:
                        t0 = time.perf_counter()
                        d = review(threads[c["thread"]], sit, inv, g, name, pol)
                        row |= {"action": d.action.value, "packs": g.packs, "plan": d.plan.model_dump() if d.plan else None, "ms": round((time.perf_counter() - t0) * 1000, 2)}
                    fp.write(json.dumps(row) + "\n")
    print(f"Wrote {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}. Score it with: python -m scoring.score {out}")


def _sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


if __name__ == "__main__":
    main()
