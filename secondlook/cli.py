"""Command line. Same engine as the page.

    python -m secondlook four T02
    python -m secondlook review T08 --transfer closed --json
    python -m secondlook review --file my_thread.json --transfer pending
    python -m secondlook serve
    python -m secondlook live-smoke --yes-spend
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from .capacity import ROOT, Inventory
from .cases import examples
from .domain import OrderThread, Situation
from .extract import rules, sql_baseline
from .service import Decision, review

READERS = {"rules": rules.extract, "sql": sql_baseline.extract}


def _thread(a: argparse.Namespace) -> OrderThread:
    if getattr(a, "file", None):
        return OrderThread.model_validate_json(Path(a.file).read_text(encoding="utf-8"))
    if a.example not in examples():
        raise SystemExit(f"Choose one of {', '.join(examples())}, or pass --file.")
    return examples()[a.example][1]


def _show(d: Decision) -> None:
    e = d.extraction
    print(f"Next step   {d.action.value}\nWhy         {d.why}\nWho acts    {d.next_party}")
    if d.question_note:
        print(f"Question    {d.question_note}")
    if d.draft:
        print(f"Draft       [{d.draft.to}] {d.draft.text}")
    print(f"Order       {e.packs} packs, delivery={e.receipt}, status={e.gate}  (read by {d.extractor})")
    for name, spans in (("quantity", e.quantity_evidence), ("delivery", e.receipt_evidence), ("status", e.gate_evidence)):
        for s in spans:
            print(f"  {name:9} {s.message_id}: “{s.quote}”")
    for u in e.unresolved:
        print(f"  open      {u}")
    print(f"Stock       hub 1 can make {d.capacity.hub1}, hub 2 can make {d.capacity.hub2}")
    for i in d.evidence_issues:
        print(f"Check       {i.message}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="secondlook", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    for name in ("review", "four"):
        c = sub.add_parser(name)
        c.add_argument("example", nargs="?", default="T02")
        c.add_argument("--file", help="JSON with card and messages")
        c.add_argument("--reader", choices=READERS, default="rules")
        c.add_argument("--scale", choices=("mini", "full"), default="mini")
        if name == "review":
            c.add_argument("--transfer", choices=("confirmed", "pending", "closed"), required=True)
            c.add_argument("--hold", type=int, default=0, help="extra units of each color held at hub 2")
            c.add_argument("--json", action="store_true")
    s = sub.add_parser("serve")
    s.add_argument("--port", type=int, default=8000)
    s.add_argument("--scale", choices=("mini", "full"), default="mini")
    live = sub.add_parser("live-smoke", help="one paid Claude request on one synthetic conversation")
    live.add_argument("example", nargs="?", default="T02")
    live.add_argument("--yes-spend", action="store_true")
    a = p.parse_args(argv)

    if a.cmd == "serve":
        import uvicorn

        os.environ["SECOND_LOOK_SCALE"] = a.scale
        print(f"Open http://127.0.0.1:{a.port}")
        uvicorn.run("secondlook.api:create_app", factory=True, host="127.0.0.1", port=a.port, log_level="warning")
        return 0
    if a.cmd == "live-smoke":
        return _live(a)

    thread, inv = _thread(a), Inventory(a.scale)
    reading = READERS[a.reader](thread)
    if a.cmd == "review":
        d = review(thread, Situation(transfer=a.transfer, extra_hold_hub2=a.hold), inv, reading, a.reader)
        print(json.dumps(d.model_dump(mode="json"), ensure_ascii=False, indent=1)) if a.json else _show(d)
        return 0
    for m in thread.messages:
        print(f"{m.id} {m.role:12} {m.text}")
    print(f"\nOne reading, four situations ({a.reader}):\n{'transfer':11}{'hold':>5}{'hub 1':>7}{'hub 2':>7}  next step")
    for t, h in (("confirmed", 0), ("pending", 0), ("closed", 0), ("closed", 20)):
        d = review(thread, Situation(transfer=t, extra_hold_hub2=h), inv, reading, a.reader)  # type: ignore[arg-type]
        print(f"{t:11}{h:>5}{d.capacity.hub1:>7}{d.capacity.hub2:>7}  {d.action.value}")
    return 0


def _live(a: argparse.Namespace) -> int:
    from .extract.claude import MAX_TOKENS, PRICES, ClaudeExtractor, ModelProblem

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY is not set. Nothing was sent.", file=sys.stderr)
        return 2
    c = ClaudeExtractor(max_requests=1, trace_dir=ROOT / ".local" / "traces")
    price = PRICES.get(c.model)
    cap = f"at most about ${MAX_TOKENS * price[1] / 1e6 + 0.02:.2f}" if price else "at a price this tool does not know"
    if not a.yes_spend:
        print(f"This sends one synthetic conversation to {c.model}, {cap}. Add --yes-spend to go ahead. Nothing was sent.")
        return 2
    thread = _thread(a)
    try:
        reading = c(thread)
    except ModelProblem as e:
        print(f"No usable reading: {e}. Outcome recorded as '{e.kind}'.")
        return 1
    finally:
        t = c.traces[0]
        print({k: t.get(k) for k in ("model", "outcome", "stop_reason", "input_tokens", "output_tokens", "usd", "latency_ms", "request_id")})
    _show(review(thread, Situation(transfer="closed"), Inventory("mini"), reading, "claude"))
    print("\nOne request shows that the connection and schema work. It says nothing about accuracy.")
    return 0
