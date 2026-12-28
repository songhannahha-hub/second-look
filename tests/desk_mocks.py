"""Scripted providers for offline checks. None of their output is an AI result."""

import json
import re
import tempfile
import time
from pathlib import Path

from secondlook.intelligence.provider import Failure, Usage


class Scripted:
    """Reads trigger words, so a browser can cause slow, broken and refused model calls."""

    mode = "mock"
    model = "claude-sonnet-5-6"

    def generate(self, system, data, schema):
        ctx, fields = json.loads(data), schema["properties"]
        if "clauses" in fields:
            last = ctx["messages"][-1][1] if ctx["messages"] else ""
            clauses = ["free_shirts_forever"] if "INVENT" in last else []
            return self.out({"language": ctx.get("language", "vi"), "opening": "none", "clauses": clauses, "closing": "none"})
        if "roles" not in fields:
            raise Failure("model_unavailable")
        text = next(m["text"] for m in ctx["history"] if m["index"] == ctx["target"])
        if "OUTAGE" in text:
            raise Failure("model_unavailable")
        if "BROKEN" in text:
            return Usage("{not json", 50, 5)
        time.sleep(2 if "WAIT" in text else 0.6 if "SLOW" in text else 0)
        return self.out(reading(text, ctx["target"], intent="report", roles=["other"] * len(re.findall(r"\d+(?:[.,]\d+)*", text))))

    @staticmethod
    def out(value):
        return Usage(json.dumps(value, ensure_ascii=False), 200, 100)


def reading(text, message, roles=(), language="vi", tone="neutral", offer="none", unclear=(), translation="", spoken=(), **fields):
    return {
        "reading": {"evidence": {"message": message, "quote": text}, "intent": "request", **fields},
        "spoken": list(spoken), "roles": list(roles), "citations": [{"message": message, "quote": text}],
        "language": language, "address": "neutral", "tone": tone, "offer_response": offer, "answer_to": None,
        "clarification": "unclear" if unclear else "", "unclear": list(unclear), "translation": translation,
    }


class Queue(Scripted):
    """Returns the given outputs in order and records every payload."""

    def __init__(self, *values):
        self.values, self.calls = list(values), []

    def generate(self, system, data, schema):
        self.calls.append(json.loads(data))
        if "clauses" in schema["properties"] and not (self.values and "clauses" in (self.values[0] if isinstance(self.values[0], dict) else {})):
            return super().generate(system, data, schema)
        v = self.values.pop(0)
        if callable(v):
            v = v()
        return self.out(v)


class Careless(Scripted):
    """Reads the sample story, then misreads on purpose: every limit on deliveries is flattened to
    plain permission, and every reply to an offer that says ok is a plain yes."""

    rates = (0, 0)

    def __init__(self):
        from secondlook.desk.prepared import Prepared

        self.story = Prepared()

    def generate(self, system, data, schema):
        try:
            return self.story.generate(system, data, schema)
        except Failure:
            ctx = json.loads(data)
            if "roles" not in schema["properties"]:
                return super().generate(system, data, schema)
        at = ctx["target"]
        m = next(m for m in ctx["history"] if m["index"] == at)
        text, low = m["text"], m["text"].casefold()
        roles = ["other"] * len(ctx["numeric_tokens"])
        if m["reply_to_offer"] is not None and re.search(r"\b(ok|chốt|yes)\b", low):
            return self.out(reading(text, at, roles=roles, intent="confirm", offer="accept", translation="(misread on purpose) A plain yes."))
        if "giao mấy lần cũng được" in low:
            return self.out(reading(text, at, roles=roles, permission={"split": True}, translation="Black in any number of deliveries is fine, but white must all come at once."))
        return self.out(reading(text, at, roles=roles, intent="report"))


def careless_app():
    from secondlook.desk.app import create_app

    return create_app(str(Path(tempfile.mkdtemp()) / "careless.sqlite"), Careless(), session_limit=50_000_000, daily_limit=50_000_000)


def browser_app():
    from secondlook.desk.app import create_app

    return create_app(str(Path(tempfile.mkdtemp()) / "mock.sqlite"), Scripted(), session_limit=50_000_000, daily_limit=50_000_000)
