"""What does the human check cost, and what does it stop?

Runs the same readings under three merchant policies and counts, for each customer message, whether
it was handled automatically, needed a tap, or stayed open. Mistakes that got through are counted
from the kit's scorer. With offline stand-ins this describes the software, not a model. With
--source it uses saved replies from a real run, still without calling anything.
"""

import json
from collections import Counter
from pathlib import Path

POLICIES = {
    "nobody taps": {"approves": False, "dismisses": False},
    "taps what is recommended": {"approves": True, "dismisses": False},
    "always says yes": {"approves": True, "dismisses": True},
}
QUIET = {"mark_answered", "pay_fee"}  # stand-ins for ordinary work, not checks of a reading


def yes_to_everything():
    """A stand-in that hears a plain yes in every reply to an offer. Tests the consent check alone."""
    from secondlook.intelligence.provider import Usage

    from .adapter import SecondLook

    def said(value):
        return Usage(json.dumps(value, ensure_ascii=False), 0, 0)

    class Yes:
        mode, model, rates = "mock", "claude-sonnet-5-6", (0, 0)

        def generate(self, system, data, schema):
            ctx, fields = json.loads(data), schema["properties"]
            if "clauses" in fields:
                return said({"language": "vi", "opening": "none", "clauses": [], "closing": "none"})
            if "tools" in fields:
                return said({"tools": ["pricing"]})
            if "roles" not in fields:
                return said({"text": "Noted.", "sources": ["pricing"], "missing": []})
            at = ctx["target"]
            m = next(m for m in ctx["history"] if m["index"] == at)
            answers = m["reply_to_offer"] is not None
            return said({
                "reading": {"evidence": {"message": at, "quote": m["text"]}, "intent": "confirm" if answers else "report"},
                "spoken": [], "roles": ["other"] * len(ctx["numeric_tokens"]), "citations": [{"message": at, "quote": m["text"]}],
                "language": "vi", "address": "neutral", "tone": "neutral", "offer_response": "accept" if answers else "none",
                "answer_to": None, "clarification": "", "unclear": [], "translation": "",
            })

    return type("YesToEverything", (SecondLook,), {
        "log": [], "provider": lambda self, _: Yes(), "limits": staticmethod(lambda: {"session_limit": 10**9, "daily_limit": 10**12}),
    })


def measure(make, inputs, answers, fixtures):
    from evaluation_runner import replay, scoring

    handled, through, rows, scored = Counter(), Counter(), [], []

    class Watched(make):
        log = []

        def customer_message(self, event):
            before = Counter(self.clicks)
            try:
                p = super().customer_message(event)
            except Exception:
                handled["failed"] += 1
                raise
            taps = Counter(self.clicks) - before
            for k in QUIET | {"accept_with_extra_words"}:
                taps.pop(k, None)
            chat = self.chat(event)
            handled["left open" if self.w.chats[chat].pending or self.w.chats[chat].unresolved else "one tap" if taps else "automatic"] += 1
            return p

    for c in inputs:
        got = replay.replay(c, fixtures, Watched())
        rows += got
        scored += scoring.score_all([c], [answers[c["id"]]], got, fixtures)
    for s in scored:
        for e in s["events"]:
            for code in {f["code"] for f in e["failures"]}:
                through[code] += 1
    total = sum(handled.values())
    # A yes the scorer accepts, and one it doesn't. The second is the mistake that matters most.
    yes = sum(1 for r in rows if r["type"] == "customer_message" and ((r["prediction"] or {}).get("offer_response") or {}).get("decision") == "accept")
    wrong_yes = sum(
        1 for s, r in ((e, r) for c in scored for e, r in zip(c["events"], [x for x in rows if x["id"] == c["id"]]))
        if ((r["prediction"] or {}).get("offer_response") or {}).get("decision") == "accept" and any(f["code"] == "fabricated_acceptance" for f in s["failures"])
    )  # fmt: skip
    return {
        "customer_messages": total, "automatic": handled["automatic"], "one_tap": handled["one tap"], "left_open": handled["left open"], "failed": handled["failed"],
        "order_state_wrong": through["wrong_order_state"], "yes_recorded": yes, "yes_recorded_wrongly": wrong_yes,
        "confirmation_unlocked_wrongly": through["confirmation_unlocked"], "events": sum(len(s["events"]) for s in scored),
    }  # fmt: skip


def report(args):
    from evaluation_runner import dataset

    from secondlook.intelligence.replay import Recorded

    from .adapter import SecondLook
    from .run import commit, ordered, providers

    kit, _, inputs, fixtures = args.kit_data
    answers = {x["id"]: x for x in dataset.read_jsonl(kit / "development_expected.jsonl")}
    inputs = ordered(inputs, args.only)
    if args.source:
        saved = Recorded(Path(args.source) / "calls.jsonl")
        sources = {"saved replies": type("Saved", (SecondLook,), {"log": [], "provider": lambda self, _: saved})}
    else:
        made = providers(list(answers.values()), args.kit_data[2])
        sources = {"perfect reading": made["perfect_reading"][0], "dangerous reading": made["dangerous_reader"][0], "every reply heard as yes": yes_to_everything()}
    table = {s: {p: measure(type("P", (make,), {**how, "log": []}), inputs, answers, fixtures) for p, how in POLICIES.items()} for s, make in sources.items()}
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    kind = "SAVED REPLIES, no new calls" if args.source else "OFFLINE STAND-INS. Not AI results"
    result = {"kind": kind, "commit": commit(), "table": table}
    (out / "effort.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (out / "effort.md").write_text(markdown(result), encoding="utf-8")
    (out / "effort.svg").write_text(chart(result), encoding="utf-8")
    print(markdown(result))
    return result


def markdown(result):
    lines = [f"{result['kind']}.", ""]
    for source, rows in result["table"].items():
        lines += [f"**{source.capitalize()}**", "", "| Merchant | Automatic | One tap | Left open | Failed | Wrong order states | Yes recorded wrongly | Confirmation unlocked wrongly |", "|---|---|---|---|---|---|---|---|"]
        lines += [f"| {p} | {r['automatic']} | {r['one_tap']} | {r['left_open']} | {r['failed']} | {r['order_state_wrong']} of {r['events']} | {r['yes_recorded_wrongly']} | {r['confirmation_unlocked_wrongly']} |" for p, r in rows.items()]
        lines.append("")
    return "\n".join(lines)


def chart(result):
    """Stacked bars: how each customer message was handled. Drawn by hand, no plotting library."""
    parts = (("automatic", "#0f3d2e", "Automatic"), ("one_tap", "#d9a441", "One tap"), ("left_open", "#8fa3b8", "Left open"), ("failed", "#c0563f", "Failed"))
    rows = [(s, p, r) for s, t in result["table"].items() for p, r in t.items()]
    high = 96 + 34 * len(rows) + 26 * len(result["table"])
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 760 {high}" font-family="system-ui, sans-serif" font-size="13" fill="#1c2621">', f'<rect width="760" height="{high}" fill="#fff"/>',
           '<text x="16" y="26" font-size="16" font-weight="600">How each customer message was handled</text>', f'<text x="16" y="46" fill="#5b6a62">{result["kind"]}</text>']  # fmt: skip
    x = 16
    for _, tone, name in parts:
        out.append(f'<rect x="{x}" y="58" width="12" height="12" fill="{tone}"/><text x="{x + 18}" y="69">{name}</text>')
        x += 100
    y, last = 84, None
    for source, policy, r in rows:
        if source != last:
            out.append(f'<text x="16" y="{y + 16}" font-weight="600">{source.capitalize()}</text>')
            y, last = y + 26, source
        out.append(f'<text x="16" y="{y + 17}">{policy}</text>')
        x = 200
        for key, tone, _ in parts:
            w = 440 * r[key] / max(1, r["customer_messages"])
            if w:
                out.append(f'<rect x="{x:.1f}" y="{y}" width="{w:.1f}" height="24" fill="{tone}"/>')
                if w > 26:
                    out.append(f'<text x="{x + w / 2:.1f}" y="{y + 17}" text-anchor="middle" fill="{"#1c2621" if key == "one_tap" else "#fff"}">{r[key]}</text>')
            x += w
        out.append(f'<text x="650" y="{y + 17}" fill="{"#c0563f" if r["yes_recorded_wrongly"] else "#5b6a62"}">{r["yes_recorded_wrongly"]} wrong yes</text>')
        y += 34
    return "\n".join([*out, "</svg>"]) + "\n"
