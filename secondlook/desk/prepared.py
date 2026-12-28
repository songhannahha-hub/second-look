"""Prepared examples for use without a key.

These readings were written by hand for the sample customers. No model produced them, and the
interface says so. They pass through the same reader checks, engine and approval rules as live
output, so the walkthrough exercises real code. Any other message is reported as unread.
"""

import json
import re
import unicodedata
from pathlib import Path

from ..intelligence.provider import Failure, Usage, redact

FILE = Path(__file__).with_name("prepared.json")


def norm(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def examples():
    out = {}
    for row in json.loads(FILE.read_text(encoding="utf-8")):
        for a in row.get("as", [None]):
            text = row["text"]
            if a:
                text = text.replace("{a}", a).replace("{A}", a.capitalize())
            out[norm(redact(text))] = row
    return out


def find(lines, want):
    hits = [x for x in lines if all(x.get(k) == v for k, v in want.items())]
    return hits[0] if len(hits) == 1 else None


def operations(rows, order, prefix):
    """Turn 'two white to black' into engine operations against the current lines."""
    lines = [dict(x) for x in order["lines"]]
    out = []
    for i, op in enumerate(rows):
        k = op["op"]
        if k == "add":
            same = find(lines, {f: op["at"].get(f) for f in ("product", "color", "size")})
            if same:
                out.append({"kind": "increase", "ids": [same["id"]], "quantity": op["n"]})
            else:
                out.append({"kind": "add", "ids": [f"{prefix}{i}"], "quantity": op["n"], "attributes": op["at"]})
        elif k == "size_all":
            if not lines:
                return None
            out.append({"kind": "attributes", "ids": [x["id"] for x in lines], "attributes": {"size": op["size"]}})
        elif k == "scale_to":
            if len(lines) != 1:
                return None
            out.append({"kind": "set", "ids": [lines[0]["id"]], "quantity": op["n"]})
        elif k == "move":
            source = find(lines, op["from"])
            if not source or source["quantity"] < op["n"]:
                return None
            to = find(lines, {"product": source["product"], "size": source["size"], **op["to"]})
            row = {"kind": "move", "ids": [source["id"]], "quantity": op["n"], "target": to["id"] if to else f"{prefix}{i}"}
            if not to:
                row["attributes"] = op["to"]
            out.append(row)
    return out


class Prepared:
    mode = "recorded_example"
    model = "prepared-examples"
    rates = (0, 0)

    def __init__(self):
        self.rows = examples()

    def generate(self, system, data, schema):
        fields, ctx = schema.get("properties", {}), json.loads(data)
        if "clauses" in fields:  # writer: use every required clause, in order
            return self.out({"language": ctx.get("language", "vi"), "opening": "none", "clauses": [], "closing": "none"})
        if "roles" not in fields:  # private questions in free text need a live model
            raise Failure("offline")
        text = next(m["text"] for m in ctx["history"] if m["index"] == ctx["target"])
        row = self.rows.get(norm(text))
        if row is None:
            raise Failure("offline")
        r = dict(row.get("reading", {}))
        if row.get("needs") and not any(c["kind"] == row["needs"] for c in ctx["conditions"]):
            r.pop("released", None)
        clear = row.get("unclear", [])
        if row.get("ops"):
            ops = operations(row["ops"], ctx["order"], f"m{ctx['target']}-")
            if ops is None:
                clear = ["target_line"]
            else:
                r["operations"] = ops
        if clear:
            r = {"intent": "unknown"}
        offered = ctx.get("current_offer") is not None
        response = row.get("offer") if offered else None
        if row.get("offer") and not offered:
            r = {"intent": "confirm", "questions": r.get("questions", [])}
        return self.out({
            "reading": {"intent": "report", **r, "evidence": {"message": ctx["target"], "quote": text}},
            "spoken": [],
            "roles": row.get("roles", []),
            "citations": [{"message": ctx["target"], "quote": q} for q in row.get("cite", [text])],
            "language": row.get("language", "vi"),
            "address": "neutral",
            "tone": row.get("tone", "neutral"),
            "offer_response": response or "none",
            "answer_to": None,
            "clarification": "Needs the customer's meaning" if clear else "",
            "unclear": clear,
            "translation": row["tr"],
        })

    @staticmethod
    def out(value):
        return Usage(json.dumps(value, ensure_ascii=False), 0, 0)


def template(role, system, payload, output):
    """Compose from required clauses only. Used when a provider fails after a message was read."""
    return output.model_validate(
        {"language": payload.get("language", "vi"), "opening": "none", "clauses": [], "closing": "none"}
    )


def numbers(text):
    return re.findall(r"\d+(?:[.,]\d+)*", redact(text))
