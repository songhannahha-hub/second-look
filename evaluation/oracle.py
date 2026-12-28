"""TEST ONLY. A provider that reads the answer file, to check the adapter and measure capability.

It answers "if every message were understood perfectly, what could the product represent and
enforce?" Its scores say nothing about AI quality. It is never importable from the product, the
adapter doesn't know it exists, and `evaluation.run live` refuses it.
"""

import json
import re
from collections import Counter

from secondlook.commerce.models import Condition
from secondlook.intelligence.provider import Usage

from .adapter import SecondLook, topic

WORDS = {"đôi": 2, "một": 1, "hai": 2, "ba": 3, "bốn": 4, "năm": 5, "sáu": 6, "bảy": 7, "tám": 8, "chín": 9, "mười": 10, "chục": 10, "tá": 12, "nửa chục": 5}


def number(raw):
    return int(re.sub(r"[.,]", "", raw)) if re.fullmatch(r"\d{1,6}|\d{1,3}[.,]\d{3}", raw) else None


class Oracle:
    mode = "mock"
    model = "claude-sonnet-5-6"

    def __init__(self, checkpoints, events):
        self.by_text = {}
        for e, k in zip(events, checkpoints):
            self.by_text.setdefault(e["text"], []).append(k)

    def generate(self, system, data, schema):
        ctx, fields = json.loads(data), schema["properties"]
        if "clauses" in fields:
            return self.out({"language": ctx.get("language", "vi"), "opening": "none", "clauses": [], "closing": "none"})
        if "roles" in fields:
            return self.out(self.read(ctx))
        k = self.pop(ctx["question"])
        a = k["private_answer"]
        if "tools" in fields:
            self.private = a
            trial = self.trial(ctx["order"]["lines"], a["trial_lines"]) if a["trial_lines"] is not None else None
            sums = self.sums(ctx["question"], a["must_state_amounts"])
            return self.out({"tools": ["trial", "pricing"] if trial else ["pricing", "catalog", "delivery", "history", "changes"], "trial": trial, "sums": sums})
        # Quote only figures the selected records contain. The checker rejects anything else.
        known = set(re.findall(r"\d+", json.dumps(ctx["results"], ensure_ascii=False)))
        figures = [n for n in self.private["must_state_amounts"] if str(n) in known]
        text = "Figures: " + ", ".join(map(str, figures))
        return self.out({"text": text if figures else "Noted.", "sources": list(ctx["results"])[:12], "missing": []})

    @staticmethod
    def sums(question, wanted):
        """Shares and remainders the question names outright, as a planner would list them."""
        out = []
        for n in map(int, re.findall(r"\d+", question)):
            if "%" in question:
                out += [{"op": "percent", "left": name, "right": n} for name in ("goods", "total_one_trip")]
            elif re.search(r"\d\s*k\b", question):
                out.append({"op": "subtract", "left": "total_one_trip", "right": n * 1000})
        return out[:3] if wanted else []

    def pop(self, text):
        rows = self.by_text[text]
        self.last = rows.pop(0) if len(rows) > 1 else rows[0]
        return self.last

    @staticmethod
    def trial(now, want):
        """The simplest change that turns the current lines into the expected trial."""
        rows = {(x["product"], x["color"], x["size"]): x for x in now}
        ops, seen = [], set()
        for i, x in enumerate(want):
            key = (x["product"], x["color"], x["size"])
            seen.add(key)
            if key not in rows:
                ops.append({"kind": "add", "ids": [f"t{i}"], "quantity": x["quantity"], "attributes": {k: x[k] for k in ("product", "color", "size", "unit")}})
            elif rows[key]["quantity"] != x["quantity"]:
                ops.append({"kind": "set", "ids": [rows[key]["id"]], "quantity": x["quantity"]})
        ops += [{"kind": "remove", "ids": [x["id"]]} for key, x in rows.items() if key not in seen]
        return {"operations": ops} if ops else None

    def read(self, ctx):
        text = next(m["text"] for m in ctx["history"] if m["index"] == ctx["target"])
        k = self.pop(text)
        required, state = k["intents_required"] or [], k["state"]
        ops, area = [], None
        for op in k["operations"]:
            if op["kind"] == "area":
                area = op["value"]
            else:
                row = {x: op[x] for x in ("kind", "ids", "quantity", "target") if op.get(x) is not None}
                attrs = {a: v for a, v in (op.get("attributes") or {}).items() if v is not None}
                ops.append({**row, **({"attributes": attrs} if attrs else {})})
        ops = self.fold(ops)
        tokens = [number(t) for t in ctx["numeric_tokens"]]
        need = Counter(op["quantity"] for op in ops if "quantity" in op)
        roles, spoken = [], []
        for t in tokens:
            if t is not None and need[t]:
                need[t] -= 1
                roles.append("operation")
            else:
                roles.append("other")
        low = text.casefold()
        for value, n in need.items():
            for word, v in WORDS.items():
                if n and v == value and len(re.findall(rf"(?<!\w){word}(?!\w)", low)) == 1 and word not in [s["quote"] for s in spoken]:
                    spoken.append({"quote": word, "role": "operation"})
                    n -= 1
        asked = {topic(q["topic"]) for q in ctx["questions"] if q["answered_by"] is None}
        known = {(c["kind"], c["day"]) for c in ctx["conditions"]}
        conditions, seen = [], set()
        wanted = list(state["conditions"])
        if state["permissions"]["split"] == "refused" and ("single", None) not in known:
            wanted.append({"kind": "single", "value": None})  # the backend's record of "one trip only"
        for c in wanted:
            if c["kind"] == "single" and state["permissions"]["split"] != "refused":
                continue  # comes from a signed document, not from this message
            if c["kind"] in ("before", "by", "free_shipping", "no_extra_fee", "single") and (c["kind"], c["value"]) not in known | seen:
                seen.add((c["kind"], c["value"]))
                conditions.append(Condition(kind=c["kind"], day=c["value"]).model_dump(mode="json"))
            elif c["kind"] not in ("before", "by", "free_shipping", "no_extra_fee", "single") and ("other", text) not in seen and not any(m.get("text") for m in ctx["conditions"]):
                seen.add(("other", text))
                conditions.append({"kind": "other", "text": text})
        split = state["permissions"]["split"]
        had = any(p["split"] for p in ctx["permissions"])
        permission = {"split": True, "requirements": conditions if split == "conditional" else []} if split in ("granted", "conditional") and not had else None
        if permission and permission["requirements"]:
            conditions = []
        offer = "accept" if "accept_offer" in required else "refuse" if "decline_offer" in required else "none"
        main = next((i for i in ("cancel_request", "hypothetical", "request", "question", "report", "confirm") if i in required), "report")
        if (ops or area or conditions or permission) and main not in ("hypothetical", "cancel_request"):
            main = "request"
        clarify = k["clarification"]["required"]
        # "Let me think about it" needs no question, so it is an ordinary report.
        unclear = "unclear" in required and not ops and bool(clarify)
        if unclear:
            ops, main = [], "unknown"
        if main == "hypothetical":
            ops, area, conditions, permission = [], None, [], None
        return {
            "reading": {"released": ["single"] if split != "refused" and ("single", None) in known else [], "evidence": {"message": ctx["target"], "quote": text}, "intent": main, "operations": ops, "area": area, "conditions": conditions, "permission": permission, "questions": sorted(set(state["open_questions"]) - asked)},
            "spoken": spoken, "roles": roles, "citations": [{"message": ctx["target"], "quote": text}], "language": "en" if "en" in getattr(self, "language", []) else "vi",
            "address": "neutral", "tone": "neutral", "offer_response": offer, "answer_to": ctx["target"] - 1 if "confirm" in required and any(m["index"] == ctx["target"] - 1 and m["author"] == "merchant" for m in ctx["history"]) else None, "clarification": "unclear" if unclear else "", "unclear": clarify, "translation": "",
        }

    @staticmethod
    def fold(ops):
        """Use the engine's grouped operations where one number applies to several lines."""
        out = []
        for op in ops:
            prev = out[-1] if out else None
            grouped = {"increase": "each_add", "decrease": "each_subtract"}.get(op["kind"])
            if prev and grouped and prev.get("quantity") == op.get("quantity") and prev["kind"] in (op["kind"], grouped):
                prev["kind"] = grouped
                prev["ids"] = [*prev["ids"], *op["ids"]]
                continue
            out.append({**op, "ids": list(op["ids"])})
        return out

    @staticmethod
    def out(value):
        return Usage(json.dumps(value, ensure_ascii=False), 1000, 200)


def adapter(expected, inputs):
    answers = {x["id"]: x for x in expected}
    events = {x["id"]: x["events"] for x in inputs}

    class Checked(SecondLook):
        log = []

        def provider(self, conversation_id):
            p = Oracle(answers[conversation_id]["checkpoints"], events[conversation_id])
            p.language = answers[conversation_id]["language"]
            return p

        @staticmethod
        def limits():
            return {"session_limit": 10**9, "daily_limit": 10**12}

    return Checked
