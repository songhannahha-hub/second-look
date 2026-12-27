"""Opt-in development probe. No held-out input. No automatic review or approval."""

import argparse
import json
from contextlib import closing
from pathlib import Path

from secondlook.commerce.commands import Command
from secondlook.intelligence.api import Job, create_app
from secondlook.intelligence.provider import Failure, digest

CASES = Path(__file__).resolve().parents[1] / "audit/commerce/prototype.json"
PRIVATE = [
    "What if he switches the last two white sets to black?",
    "What about three instead?",
    "Would that change the price?",
    "Okay, draft that option for him.",
    "Could we offer navy instead of white?",
    "How much would I earn if I pay both delivery fees?",
]


def seed(service, sid, chat, text=None):
    messages = "Anh cần 7 bộ thun cotton đen và 8 bộ thun cotton trắng, tất cả size L, giao nội thành."
    ops = [
        {
            "kind": "add",
            "ids": [color],
            "quantity": qty,
            "attributes": {
                "product": "cotton",
                "size": "L",
                "color": color,
                "unit": "bộ",
            },
        }
        for color, qty in (("black", 7), ("white", 8))
    ]
    actions = [
        {"kind": "open", "customer": {"name": "Demo", "id": chat}},
        {"kind": "customer", "text": messages},
        {
            "kind": "interpret",
            "reading": {
                "intent": "request",
                "area": "city",
                "operations": ops,
                "evidence": {"message": 0, "quote": messages},
            },
        },
    ]
    if text:
        actions.append({"kind": "customer", "text": text})
    version = service.store.read(sid).version
    for a in actions:
        version = service.store.run(
            sid, Command(key=f"seed{version}", expected=version, chat=chat, action=a)
        ).version
    return version


def run(service, cases, questions):
    sid = service.store.create()
    for name, text, expected in cases:
        v = seed(service, sid, name, text)
        try:
            data = service.run(
                sid, Job(key=name, expected=v, chat=name, action="respond")
            )
            item = data["interpretation"]
            lines = item.get("preview", {}).get("lines", [])
            match = {x["color"]: x["quantity"] for x in lines} == dict(
                zip(["black", "white"], expected, strict=True)
            ) and len(lines) == 2
            print(
                name,
                "valid",
                item["valid"],
                "quantity comparison only",
                match,
                "manual review",
                json.dumps(data, ensure_ascii=False),
            )
        except Failure as e:
            print(name, str(e))
            if str(e) == "budget_exhausted":
                return
    if questions:
        v = seed(service, sid, "merchant")
        for i, q in enumerate(questions):
            try:
                data = service.run(
                    sid,
                    Job(
                        key=f"m{i}",
                        expected=v,
                        chat="merchant",
                        action="ask",
                        question=q,
                    ),
                )
                print(
                    "private", i, "manual review", json.dumps(data, ensure_ascii=False)
                )
            except Failure as e:
                print("private", i, str(e))
                break
    with closing(service.store.connect()) as db:
        print(
            "calls, reserved or charged micro-USD",
            db.execute(
                "SELECT count(*),sum(cost) FROM ai_usage WHERE s=?", (digest(sid),)
            ).fetchone(),
        )


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--yes-spend", action="store_true")
    p.add_argument("--limit", type=int, choices=range(1, 13), default=1)
    p.add_argument("--private", action="store_true")
    args = p.parse_args()
    cases = json.loads(CASES.read_text())[: args.limit]
    questions = PRIVATE if args.private else []
    if not args.yes_spend:
        print(
            "Dry run. No calls. Maximum calls if enabled",
            2 * (len(cases) + len(questions)),
        )
        return
    service = create_app().state.service
    if service.g.mode != "live":
        p.error("Live configuration required")
    run(service, cases, questions)


if __name__ == "__main__":
    main()
