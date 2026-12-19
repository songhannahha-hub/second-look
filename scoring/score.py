"""Scores frozen predictions against the answer key, in its own process.

This is the only code in the repository that opens the key. The application
cannot import it (tests/test_boundaries.py). Test errors are reported as totals
only; --errors works for demo and dev.

    python -m scoring.score runs/dev-offline --errors
    python -m scoring.score agreement
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import Counter, defaultdict
from itertools import product
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parent.parent
ASKS_BUYER = {"ask_delivery", "ask_unit"}
ACTIONABLE = {"primary", "consolidate", "two_drops"}


def _jsonl(p: Path) -> list[dict]:
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines()]


def _key(split: str) -> dict[str, dict]:
    wanted = {c["case_id"]: c for c in _jsonl(ROOT / "cases" / f"{split}.jsonl")}
    gold = {g["case_id"]: g for g in _jsonl(ROOT / "eval" / "gold.jsonl")}
    return {cid: {**{k: gold[cid][k] for k in ("packs", "receipt", "gate", "decision")}, **{k: c[k] for k in ("thread", "transfer")}} for cid, c in wanted.items()}


def _stock(split: str, scale: str) -> dict[str, tuple[int, int]]:
    """Hub capacities from the kit's own SQL, not the application's query."""
    db = duckdb.connect()
    db.execute("CREATE TEMP TABLE inputs AS FROM read_json_auto(?, format='newline_delimited')", [str(ROOT / "cases" / f"{split}.jsonl")])
    db.execute((ROOT / "capacity.sql").read_text().replace("@scale", str(ROOT / scale)))
    return {c: (a, b) for c, a, b in db.execute("SELECT case_id, max(capacity) FILTER (hub=1), max(capacity) FILTER (hub=2) FROM limits_by_case GROUP BY 1").fetchall()}


def wrong_commitment(p: dict, g: dict, stock: tuple[int, int]) -> list[str]:
    """Read the plan's numbers, ignore its label."""
    plan = p.get("plan")
    if not plan:
        return []
    h1, h2, drops = plan["hub1_packs"], plan["hub2_packs"], plan["buyer_deliveries"]
    out = []
    if g["gate"] != "ok":
        out.append("not an order")
    if h1 + h2 != g["packs"]:
        out.append("wrong quantity")
    if h1 > stock[0] or h2 > stock[1]:
        out.append("exceeds stock")
    if h2 and g["receipt"] == "primary":
        out.append("wrong warehouse")
    if drops > 1 and g["receipt"] != "many":
        out.append("unauthorized second delivery")
    if h2 and drops == 1 and g["transfer"] != "confirmed":
        out.append("unconfirmed transfer")
    return out


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    p, d = k / n, 1 + z * z / n
    mid, half = p + z * z / (2 * n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (mid - half) / d, (mid + half) / d


def score(rows: list[dict], key: dict[str, dict], stock: dict[str, tuple[int, int]]) -> dict:
    if not key or len(rows) != len(key) or {r["case_id"] for r in rows} != set(key):
        raise ValueError("Every scenario must have exactly one prediction.")
    by_thread: dict[str, list[bool]] = defaultdict(list)
    harms: dict[str, int] = defaultdict(int)
    s = defaultdict(int)
    for r in rows:
        g = key[r["case_id"]]
        hit = r["action"] == g["decision"]
        by_thread[g["thread"]].append(hit)
        asked, needed = r["action"] in ASKS_BUYER, g["decision"] in ASKS_BUYER
        why = wrong_commitment(r, g, stock[r["case_id"]])
        for w in why:
            harms[w] += 1
        s["correct_action"] += hit
        s["correct_quantity"] += r["action"] != "model_error" and r["packs"] == g["packs"]
        s["buyer_questions"] += asked
        s["unnecessary_questions"] += asked and not needed
        s["missed_questions"] += needed and not asked
        s["necessary_questions"] += needed
        s["plans_proposed"] += r["action"] in ACTIONABLE
        s["wrong_commitments"] += bool(why)
        s["human_reviews"] += r["action"] == "human_review"
        s["model_errors"] += r["action"] == "model_error"
    full = sum(all(v) for v in by_thread.values())
    lo, hi = wilson(full, len(by_thread))
    return {"scenarios": len(rows), **s, "conversations": len(by_thread), "conversations_all_correct": full,
            "conversations_95ci": [round(lo, 2), round(hi, 2)], "wrong_commitment_reasons": dict(harms),
            "per_conversation": {t: sum(v) for t, v in sorted(by_thread.items())}}  # fmt: skip


def perfect_reader(split: str, key: dict[str, dict], scale: str) -> list[dict]:
    """The answer key as an extractor: what the asking policy is worth on its own."""
    from secondlook.domain import Extraction, Situation
    from secondlook.policy import decide

    stock = _stock(split, scale)
    rows = []
    for cid, g in key.items():
        for pol in ("ask_if_missing", "ask_if_short", "outcome_aware"):
            r = decide(Extraction(packs=g["packs"], receipt=g["receipt"], gate=g["gate"]), *stock[cid], Situation(transfer=g["transfer"]), pol)
            rows.append({"case_id": cid, "reader": "answer_key", "policy": pol, "action": r.action.value, "packs": g["packs"], "plan": r.plan.model_dump() if r.plan else None})
    return rows


def _pct(xs: list[float], q: float) -> float:
    xs = sorted(xs)
    return round(xs[min(len(xs) - 1, math.ceil(q * len(xs)) - 1)], 1)


def validate_run(man: dict, key: dict, readings: list[dict], predictions: list[dict]) -> None:
    """Reject incomplete or mixed runs without disclosing individual test cases."""
    threads = Counter(g["thread"] for g in key.values())
    if (len(key) != man["scenarios"] or len(threads) != man["conversations"]
            or not threads or set(threads.values()) != {4}):
        raise ValueError("Expected four scenarios for each declared conversation.")
    readers = man["readers"]
    policies = ("ask_if_missing", "ask_if_short", "outcome_aware")
    if (not readers or "answer_key" in readers or len(set(readers)) != len(readers)
            or sorted(man["policies"]) != sorted(policies)):
        raise ValueError("Unexpected reader or policy configuration.")
    by_thread = {(r["reader"], r["thread"]): r for r in readings}
    if len(by_thread) != len(readings) or set(by_thread) != set(product(readers, threads)):
        raise ValueError("Expected one reading per reader and conversation.")
    expected = set(product(readers, policies, key))
    if len(predictions) != len(expected) or {
        (p["reader"], p["policy"], p["case_id"]) for p in predictions
    } != expected:
        raise ValueError("Missing, unexpected or duplicate predictions in the reader-policy matrix.")
    for p in predictions:
        thread = key[p["case_id"]]["thread"]
        reading = by_thread[p["reader"], thread]
        if (p["thread"] != thread or p["packs"] != reading.get("packs")
                or (p["action"] == "model_error") != ("error" in reading)):
            raise ValueError("Prediction inconsistent with its frozen reading.")
        if (p["action"] in ACTIONABLE) != bool(p["plan"]):
            raise ValueError("Action and proposed plan are inconsistent.")


def check_inputs(man: dict) -> None:
    split, scale = man["split"], man["scale"]
    if split not in {"demo", "dev", "test"} or scale not in {"mini", "full"}:
        raise ValueError("Invalid evaluation split or scale.")
    files = [f"cases/{split}.jsonl", *(f"{scale}/{t}.parquet" for t in ("stock", "reservations", "components", "variants"))]
    for name in files:
        with (ROOT / name).open("rb") as src:
            if hashlib.file_digest(src, "sha256").hexdigest() != man["inputs"].get(name):
                raise ValueError("Evaluation inputs differ from the run manifest.")


def main(argv=None) -> None:
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("run")
    a.add_argument("--errors", action="store_true")
    a.add_argument("--publish", action="store_true", help="copy manifest and totals to reports/results for the app")
    args = a.parse_args(argv)
    if args.run == "agreement":
        return agreement()
    run = Path(args.run)
    man = json.loads((run / "manifest.json").read_text())
    split = man["split"]
    if args.errors and split == "test":
        raise SystemExit("Test errors are not shown. Looking at them would turn test into dev.")
    check_inputs(man)
    key = _key(split)
    preds = _jsonl(run / "predictions.jsonl")
    readings = _jsonl(run / "readings.jsonl")
    validate_run(man, key, readings, preds)
    stock = _stock(split, man["scale"])
    groups: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in [*preds, *perfect_reader(split, key, man["scale"])]:
        groups[r["reader"], r["policy"]].append(r)
    table = {f"{rd}/{pol}": score(rows, key, stock) for (rd, pol), rows in groups.items()}
    truth = {g["thread"]: g for g in key.values()}
    fields = {
        rd: {f: sum(x.get(f) == truth[x["thread"]][f] and "error" not in x for x in readings if x["reader"] == rd) for f in ("packs", "receipt", "gate")}
        for rd in man["readers"]
    }
    latency = {rd: {"reads": len(ms), "p50_ms": _pct(ms, 0.5), "p95_ms": _pct(ms, 0.95)} for rd in man["readers"] if (ms := [x["ms"] for x in readings if x["reader"] == rd])}
    dec = [r["ms"] for r in preds if r["ms"] is not None]
    latency["decision"] = {"decisions": len(dec), "p50_ms": _pct(dec, 0.5), "p95_ms": _pct(dec, 0.95)} if dec else {}

    usage = None
    if man["claude"]:
        t = [json.loads(p.read_text()) for p in (run / "traces").glob("*.json")]
        usage = {"requests": len(t), "input_tokens": sum(x.get("input_tokens", 0) for x in t), "output_tokens": sum(x.get("output_tokens", 0) for x in t),
                 "usd": None if any(x.get("usd") is None for x in t) or len(t) != len(truth) else round(sum(x.get("usd") or 0 for x in t), 8),
                 "outcomes": {o: sum(x["outcome"] == o for x in t) for o in {x["outcome"] for x in t}}}  # fmt: skip

    def public(v: dict) -> dict:
        return {k: x for k, x in v.items() if k != "per_conversation" or (split != "test" and not man["claude"])}

    (run / "scores.json").write_text(json.dumps({"split": split, "results": {k: public(v) for k, v in table.items()}, "fields_correct": fields, "latency": latency, "usage": usage}, indent=1))

    if args.publish:
        suffix = ""
        if man["claude"]:
            suffix = "-claude-" + hashlib.sha256(json.dumps(man["claude"], sort_keys=True).encode()).hexdigest()[:16]
        dest = ROOT / "reports" / "results" / (split + suffix)
        dest.mkdir(parents=True, exist_ok=True)
        for f in ("manifest.json", "scores.json"):
            (dest / f).write_bytes((run / f).read_bytes())
    n, c = len(key), len(truth)
    print(f"{split}: {c} conversations x 4 scenarios = {n}. Scenarios within a conversation are not independent.\n")
    print(f"{'reader':15}{'policy':16}{'action':>8}{'qty':>8}{'all 4':>8}{'asked':>7}{'needless':>9}{'missed':>8}{'review':>7}{'plans':>7}{'wrong':>7}")
    for k, v in table.items():
        rd, pol = k.split("/")
        print(f"{rd:15}{pol:16}{v['correct_action']:>4}/{n}{v['correct_quantity']:>4}/{n}{v['conversations_all_correct']:>5}/{c}{v['buyer_questions']:>7}{v['unnecessary_questions']:>9}{v['missed_questions']:>5}/{v['necessary_questions']}{v['human_reviews']:>7}{v['plans_proposed']:>7}{v['wrong_commitments']:>7}")
        if v["wrong_commitment_reasons"] and pol == "outcome_aware":
            print(" " * 15 + "  wrong because: " + ", ".join(f"{x} {y}" for x, y in v["wrong_commitment_reasons"].items()))
    print("\nFields read correctly, per conversation:", json.dumps(fields))
    print("Latency:", json.dumps(latency))
    print("Model usage:", json.dumps(usage) if usage else "no model calls in this run")
    pairs = [(x, y) for x, y in (("rules", "sql"), ("rules_no_leaks", "sql"), ("claude", "rules")) if f"{x}/outcome_aware" in table and f"{y}/outcome_aware" in table]
    for x, y in pairs:
        px, py = (table[f"{z}/outcome_aware"]["per_conversation"] for z in (x, y))
        print(f"{x} vs {y}, by conversation: better {sum(px[t] > py[t] for t in px)}, worse {sum(px[t] < py[t] for t in px)}, same {sum(px[t] == py[t] for t in px)}")
    if args.errors:
        for (rd, pol), rows in groups.items():
            if pol == "outcome_aware" and rd != "answer_key":
                for r in rows:
                    g = key[r["case_id"]]
                    if r["action"] != g["decision"]:
                        print(f"  {rd:15}{g['thread']} transfer={g['transfer']:10} said {r['action']} ({r['packs']}), reference {g['decision']} ({g['packs']})")


def agreement() -> None:
    """My dev reading against the key. Dev only."""
    import sys

    sys.path.insert(0, str(ROOT / "tests"))
    from dev_reading import READING

    ref = {g["thread"]: (g["packs"], g["receipt"], g["gate"]) for s in ("demo", "dev") for g in _key(s).values()}
    same = {f: sum(READING[t][i] == ref[t][i] for t in ref) for i, f in enumerate(("packs", "receipt", "gate"))}
    print(f"Second reading vs supplied key, {len(ref)} demo and dev conversations: {same}")
    for t in ref:
        if READING[t] != ref[t]:
            print(f"  {t}: second reading {READING[t]}, key {ref[t]}")


if __name__ == "__main__":
    main()
