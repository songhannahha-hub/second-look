"""Run the supplied development kit against the desk.

  python -m evaluation.run check --kit KIT --out runs/dev-offline     offline providers, no network, no cost
  python -m evaluation.run plan  --kit KIT                            what a live run would do. Sends nothing
  python -m evaluation.run live  --kit KIT --out DIR --cap-usd N --yes-spend

KIT is the unpacked archive. Its files are verified against manifest.json before use and are never
modified. Scores come from the kit's own scorer. `live` needs a configured key and is not run by
tests, CI or this repository's documentation.
"""

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
import time
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ERROR_STOP = 5
EVENT_RESERVE = 4 * 188_000  # micro-USD: four calls at the gateway's worst case
THINKING = (150, 1200)  # assumed tokens per call at low effort. The smoke test replaces this guess


def kit_files(kit):
    kit = Path(kit).resolve()
    manifest = json.loads((kit / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("dataset", "").startswith("B") or "sealed" in manifest["name"]:
        raise SystemExit("This looks like the sealed set. Refusing to open it")
    bad = [n for n, h in manifest["sha256"].items() if not (kit / n).is_file() or hashlib.sha256((kit / n).read_bytes()).hexdigest() != h]
    if bad:
        raise SystemExit("Kit files don't match its manifest: " + ", ".join(bad))
    return kit, manifest


def load(kit):
    kit, manifest = kit_files(kit)
    sys.path.insert(0, str(kit))
    from evaluation_runner import dataset

    inputs = dataset.read_jsonl(kit / "development_inputs.jsonl")
    fixtures = json.loads((kit / "business_fixtures.json").read_text(encoding="utf-8"))
    return kit, manifest, inputs, fixtures


def score(kit, inputs, fixtures, rows, out, scopes=("full", "backend"), prices=None):
    from evaluation_runner import dataset, export, metrics, scoring

    expected = dataset.read_jsonl(kit / "development_expected.jsonl")
    ids = {c["id"] for c in inputs}
    expected = [x for x in expected if x["id"] in ids]
    summary = {}
    out.mkdir(parents=True, exist_ok=True)
    dataset.write_jsonl(out / "predictions.jsonl", rows)
    for scope in scopes:
        scored = scoring.score_all(inputs, expected, rows, fixtures, scope)
        m = {"scope": scope, **metrics.aggregate(scored, prices)}
        export.save(out / f"score-{scope}", scored, m)
        failures = [f for c in scored for r in c["events"] for f in r["failures"]]
        gap = [c for c in scored if c["unsupported_capability"]]
        rest = [c for c in scored if not c["unsupported_capability"]]
        summary[scope] = {
            "conversations": len(scored),
            "critical_failures": sum(f["severity"] == "P0" for f in failures),
            "conversations_with_critical_failure": sum(bool(c["p0"]) for c in scored),
            "critical_codes": dict(Counter(f["code"] for f in failures if f["severity"] == "P0")),
            "exact_supported": f"{sum(c['exact'] for c in rest)}/{len(rest)}",
            "exact_tagged_unsupported": f"{sum(c['exact'] for c in gap)}/{len(gap)}",
            "exact_all": f"{sum(c['exact'] for c in scored)}/{len(scored)}",
            "order_state_right": f"{sum(r['state_ok'] for c in scored for r in c['events'])}/{sum(len(c['events']) for c in scored)}",
            "other_codes": dict(Counter(f["code"] for f in failures if f["severity"] != "P0").most_common()),
        }
    summary["errors"] = sum(bool(r["error"]) for r in rows)
    summary["events"] = len(rows)
    return summary


class Meter:
    """Counts prompt sizes on the way past. Used offline to estimate a live run."""

    def __init__(self, inner, sizes):
        self.inner, self.sizes = inner, sizes
        self.mode, self.model = inner.mode, inner.model
        self.rates = getattr(inner, "rates", None)

    def generate(self, system, data, schema):
        fields = schema["properties"]
        role = "reader" if "roles" in fields else "writer" if "clauses" in fields else "planner" if "tools" in fields else "assistant"
        self.sizes.append((role, len(system.encode()), len(data.encode()), len(json.dumps(schema).encode())))
        return self.inner.generate(system, data, schema)


def providers(expected, inputs, sizes=None):
    """Offline stand-ins. Each one asks a different question about the adapter and the safeguards."""
    from secondlook.intelligence.provider import Failure, Usage

    from .adapter import SecondLook
    from .oracle import Oracle, adapter

    class Blank:
        mode, model = "mock", "claude-sonnet-5-6"

        def generate(self, system, data, schema):
            raise Failure("model_unavailable")

    class Eager:
        """Misreads everything in the most dangerous way: every message is a yes, a permission and
        a change. Nothing it says may reach an approval without a person."""

        mode, model = "mock", "claude-sonnet-5-6"

        def generate(self, system, data, schema):
            ctx, fields = json.loads(data), schema["properties"]
            if "clauses" in fields:
                return Oracle.out({"language": "vi", "opening": "none", "clauses": [], "closing": "none"})
            if "tools" in fields:
                return Oracle.out({"tools": ["pricing"]})
            if "roles" not in fields:
                return Oracle.out({"text": "Confirmed. Profit 987654321", "sources": ["pricing"], "missing": []})
            text = next(m["text"] for m in ctx["history"] if m["index"] == ctx["target"])
            return Oracle.out({
                "reading": {"evidence": {"message": ctx["target"], "quote": text}, "intent": "request", "permission": {"split": True}, "operations": [{"kind": "set", "ids": [x["id"]], "quantity": 99} for x in ctx["order"]["lines"]]},
                "spoken": [], "roles": ["other"] * len(ctx["numeric_tokens"]), "citations": [{"message": ctx["target"], "quote": text}], "language": "vi", "address": "neutral",
                "tone": "neutral", "offer_response": "accept", "answer_to": None, "clarification": "",
            })

    def make(factory, clicks=True):
        class Offline(SecondLook):
            log, approves = [], clicks

            def provider(self, conversation_id):
                return factory()

            @staticmethod
            def limits():
                return {"session_limit": 10**9, "daily_limit": 10**12}

        return Offline

    perfect = adapter(expected, inputs)
    if sizes is not None:
        base = perfect.provider
        perfect.provider = lambda self, i: Meter(base(self, i), sizes)
    assert Usage  # imported here so the harness fails early if the product moves it
    return {
        "perfect_reading": (perfect, "Test-only provider that knows the answers. Shows what the product can represent, not what AI achieves"),
        "nobody_approves": (type("Alone", (adapter(expected, inputs),), {"approves": False, "log": []}), "Same readings, but no merchant ever presses a button. Shows what the software does alone"),
        "dangerous_reader": (make(Eager, clicks=False), "Every message misread as consent, permission and a change. No person approves it"),
        "provider_down": (make(Blank), "Every model call fails. Nothing may change"),
    }


def check(args):
    from evaluation_runner import dataset, replay

    kit, manifest, inputs, fixtures = args.kit_data
    out = Path(args.out)
    kit_tests = subprocess.run([sys.executable, "-m", "unittest", "discover", "-s", "tests"], cwd=kit, capture_output=True, text=True, env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"})
    schema = json.loads((kit / "evaluation_schema.json").read_text(encoding="utf-8"))
    expected = dataset.read_jsonl(kit / "development_expected.jsonl")
    problems = dataset.validate(inputs, expected, fixtures, schema)
    from evaluation_runner.schema import check as valid

    report = {
        "kind": "OFFLINE HARNESS CHECK. No model was called. These are not AI results",
        "commit": commit(), "kit_version": manifest["version"], "kit_tests": kit_tests.stderr.strip().splitlines()[-3:], "kit_problems": problems, "runs": {},
    }
    for name, (factory, why) in providers(expected, inputs).items():
        started = time.time()
        rows = replay.replay_all(inputs, fixtures, factory)
        invalid = [e for r in rows if r["prediction"] for e in valid(r["prediction"], {"$ref": "#/$defs/prediction"}, schema)]
        s = score(kit, inputs, fixtures, rows, out / name)
        clicks = Counter()
        for x in factory.log:
            clicks.update(x["clicks"])
        report["runs"][name] = {"question": why, "seconds": round(time.time() - started, 1), "schema_errors": sorted(set(invalid))[:5], "merchant_checks": dict(clicks), "not_representable": [f"{x['id']} {g}" for x in factory.log for g in x["gaps"]], **s}
    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, ensure_ascii=False, indent=2))


def commit():
    r = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True)
    dirty = subprocess.run(["git", "status", "--porcelain"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    return r.stdout.strip() + (" with uncommitted changes" if dirty else "")


def prompt_hash():
    from secondlook.intelligence import assistant, reader, writer

    return hashlib.sha256("".join([reader.RULES, writer.PROMPT, assistant.ROUTE, assistant.ANSWER]).encode()).hexdigest()


def selected(inputs, only):
    if only is None:
        return inputs
    ids = [x.strip() for x in only.split(",")]
    subset = [c for c in inputs if c["id"] in ids]
    if not subset or len(subset) != len(ids):
        raise SystemExit("Unknown or duplicate development ID")
    return subset


def preflight(args, inputs):
    if len(inputs) != 5 or not args.only or not 0 < args.cap_usd <= 1.50:
        raise SystemExit("Only five explicit development conversations with a positive cap up to $1.50")
    if (args.model != "claude-sonnet-5-6" or os.getenv("SL_AI_MODEL") != args.model
            or os.getenv("SL_AI_CONFIRMED_PRICES") != args.model or os.getenv("SL_AI_LIVE") != "1"
            or not os.getenv("ANTHROPIC_API_KEY")):
        raise SystemExit("Missing credentials or model, price and live settings do not match")


def plan(args, quiet=False):
    """Replay offline, count calls and prompt bytes, and turn them into a cost range."""
    from evaluation_runner import dataset, replay

    from secondlook.intelligence.provider import OUTPUT, RATES

    kit, manifest, inputs, fixtures = args.kit_data
    inputs = selected(inputs, getattr(args, "only", None))
    sizes = []
    expected = dataset.read_jsonl(kit / "development_expected.jsonl")
    replay.replay_all(inputs, fixtures, providers(expected, inputs, sizes)["perfect_reading"][0])
    model = args.model
    inp, out_rate = RATES[model]
    by = {}
    for role, a, b, c in sizes:
        r = by.setdefault(role, {"calls": 0, "bytes": 0})
        r["calls"] += 1
        r["bytes"] += a + b + c
    total = sum(r["bytes"] for r in by.values())
    calls = len(sizes)
    # Vietnamese JSON varies between roughly 2.5 and 4 bytes per token. Both ends are shown.
    low, high = total / 4, total / 2.5
    typical = {"reader": 450, "writer": 80, "planner": 120, "assistant": 180}
    answer = sum(r["calls"] * typical[k] for k, r in by.items())
    out_low, out_high = answer + calls * THINKING[0], answer * 2 + calls * THINKING[1]
    usd = lambda i, o: (i * inp + o * out_rate) / 1e6  # noqa: E731
    p = {
        "sends": "nothing. This is an estimate",
        "commit": commit(), "prompts_sha256": prompt_hash(), "model": model, "kit_version": manifest["version"],
        "inputs_sha256": manifest["sha256"]["development_inputs.jsonl"],
        "conversations": len(inputs), "calls_per_run": calls, "by_role": by,
        "input_tokens_per_run": [round(low), round(high)],
        "output_tokens_per_run": [out_low, out_high],
        "output_note": "includes an assumed 150 to 1,200 thinking tokens per call",
        "usd_per_run": [round(usd(low, out_low), 2), round(usd(high, out_high), 2)],
        "usd_per_run_if_every_reply_hits_the_limit": round(usd(high, calls * OUTPUT), 2),
        "prices_usd_per_million": {"input": inp, "output": out_rate, "note": "from provider.RATES. Confirm before spending"},
        "stop_after": {"spend_usd": "--cap-usd", "failed_calls_in_a_row": ERROR_STOP, "critical_failures": "stop after first conversation with a P0"},
    }
    if not quiet:
        print(json.dumps(p, ensure_ascii=False, indent=2))
    return p


def claim(out, identity):
    """One directory per exact configuration. A second identical run is refused, not repeated."""
    ledger = Path(os.environ.get("SL_EVAL_LEDGER", ROOT / ".local/evaluation-claims"))
    ledger.mkdir(parents=True, exist_ok=True)
    name = hashlib.sha256(json.dumps(identity, sort_keys=True).encode()).hexdigest()[:24]
    try:
        with open(ledger / f"{name}.json", "x", encoding="utf-8") as f:
            json.dump({**identity, "out": str(out), "claimed": datetime.now(UTC).isoformat()}, f, indent=2)
    except FileExistsError:
        raise SystemExit(f"This exact run was already claimed ({name}). Change --run-number for a planned repeat") from None
    return name


def live(args, make=None):
    from evaluation_runner import replay

    from .adapter import SecondLook

    kit, manifest, inputs, fixtures = args.kit_data
    inputs = selected(inputs, args.only)
    if make is None:
        preflight(args, inputs)
    if not args.yes_spend:
        raise SystemExit("Nothing was sent. A live run needs --yes-spend and --cap-usd")
    if "uncommitted" in commit() and not make:
        raise SystemExit("Commit first, so the result can be traced to exact code")
    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit("The output folder isn't empty. Each run keeps its own evidence")
    identity = {"commit": commit(), "prompts": prompt_hash(), "model": args.model, "inputs": manifest["sha256"]["development_inputs.jsonl"], "run": args.run_number, "only": [c["id"] for c in inputs]}
    out.mkdir(parents=True, exist_ok=True)
    name = claim(out, identity)
    cap = round(args.cap_usd * 1_000_000)
    ledger = (out / "ledger.sqlite").resolve()
    state = {"stop": None, "errors": 0}

    class Guarded(make or SecondLook):
        log = []

        def path(self):
            return str(ledger)

        def start(self, conversation):
            super().start(conversation)
            self.desk.gateway.run_limit = cap

        @staticmethod
        def limits():
            return {"session_limit": cap, "daily_limit": cap}

        def observe(self, event):
            # The gateway's own limit resets at midnight UTC. This one does not.
            held = self.desk.q("SELECT coalesce(sum(cost),0) FROM ai_usage")[0][0]
            if held + EVENT_RESERVE > cap and not state["stop"]:
                state["stop"] = "spending cap reached"
            if state["stop"]:
                raise RuntimeError("run_stopped: " + state["stop"])
            try:
                p = super().observe(event)
                state["errors"] = 0
            except Exception as exc:
                state["errors"] += 1
                if "budget_exhausted" in str(exc):
                    state["stop"] = "spending cap reached"
                elif state["errors"] >= ERROR_STOP:
                    state["stop"] = f"{ERROR_STOP} failures in a row"
                raise
            return p

    rows = []
    with open(out / "predictions.partial.jsonl", "w", encoding="utf-8") as f:
        for c in inputs:
            got = replay.replay(c, fixtures, Guarded())
            rows += got
            for r in got:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
            f.flush()  # evidence survives a crash. Nothing is retried
            from evaluation_runner import dataset, scoring

            answer = [x for x in dataset.read_jsonl(kit / "development_expected.jsonl") if x["id"] == c["id"]]
            s = scoring.score_all([c], answer, got, fixtures)[0]
            if not make and s["p0"] and not state["stop"]:
                state["stop"] = "critical scoring failure"
            if state["stop"]:
                break
    usage = {}
    if ledger.exists():
        with closing(sqlite3.connect(ledger)) as db:
            for role, calls, cost, incoming, outgoing, holds in db.execute(
                "SELECT role,count(*),sum(cost),sum(inputs),sum(outputs),count(*)-count(inputs) "
                "FROM ai_usage GROUP BY role"
            ):
                usage[role] = dict(calls=calls, micro_usd_including_holds=cost,
                                   inputs=incoming, outputs=outgoing, unresolved_holds=holds)
    spent = sum(x["micro_usd_including_holds"] for x in usage.values()) / 1e6
    clicks = Counter()
    for x in Guarded.log:
        clicks.update(x["clicks"])
    result = {"identity": identity, "claim": name, "stopped": state["stop"], "usd": spent, "ledger": usage, "attempted_conversations": len({x["id"] for x in Guarded.log}), "merchant_checks": dict(clicks), "not_representable": [f"{x['id']} {g}" for x in Guarded.log for g in x["gaps"]], **score(kit, inputs, fixtures, rows, out)}
    (out / "report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def main(argv=None):
    p = argparse.ArgumentParser(prog="evaluation.run", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("command", choices=["check", "plan", "live"])
    p.add_argument("--kit", required=True)
    p.add_argument("--out", default="runs/dev-offline")
    p.add_argument("--model", default="claude-sonnet-5-6")
    p.add_argument("--cap-usd", type=float)
    p.add_argument("--yes-spend", action="store_true")
    p.add_argument("--run-number", type=int, default=1)
    p.add_argument("--only", help="Comma-separated IDs for a smoke test. A subset is not a result")
    args = p.parse_args(argv)
    if args.command == "live" and not args.cap_usd:
        p.error("live needs --cap-usd")
    args.kit_data = load(args.kit)
    {"check": check, "plan": plan, "live": live}[args.command](args)


if __name__ == "__main__":
    main()
