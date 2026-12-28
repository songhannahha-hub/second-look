"""Structured Messages API and durable spending reservations. No SDK retries."""

import json
import os
import re
from contextlib import closing
from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Protocol

import anthropic
from pydantic import BaseModel, ValidationError

# Standard global microdollars per million tokens expressed as USD/MTok.
RATES = {"claude-sonnet-5-6": (2, 10), "claude-sonnet-5-5": (2, 10)}
# Current Sonnet models always think, and thinking counts toward this limit and is billed as output.
OUTPUT = 6000
EFFORT = "low"


class Failure(Exception):
    pass


def check(test, code="invalid_output"):
    if not test:
        raise Failure(code)


def digest(text):
    return sha256(text.encode()).hexdigest()


PERSONAL = r"(?i)\b[\w.+-]+@[\w.-]+\.[a-z]+\b|(?:\+?84|0)(?:[ .-]?\d){8,10}\b|\b\d{9,}\b"
ADDRESS = r"(?i)\b\d+[a-z]?\s+(?:đường|duong|phố|pho|street|road|ngõ)\b[^,\n]*"


def redact(text):
    return re.sub(ADDRESS, "[address]", re.sub(PERSONAL, "[redacted]", text))


def masked(text):
    """Spans of the original text that the provider never sees."""
    return [m.span() for p in (PERSONAL, ADDRESS) for m in re.finditer(p, text)]


def clean(x):
    if isinstance(x, BaseModel):
        return clean(x.model_dump(mode="json"))
    if isinstance(x, str):
        return redact(x)
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, dict):
        return {redact(k): clean(v) for k, v in x.items()}
    return x


@dataclass(frozen=True)
class Usage:
    text: str
    incoming: int
    outgoing: int


class Provider(Protocol):
    mode: str
    model: str

    def generate(self, system: str, data: str, schema: dict) -> Usage: ...


class Claude:
    def __init__(self, model, key, http=None):
        check(model in RATES, "model_unavailable")
        self.model = model
        self.mode = "mock" if http else "live"
        self.client = anthropic.Anthropic(
            api_key=key,
            base_url="https://api.anthropic.com",
            max_retries=0,
            timeout=60.0,
            http_client=http,
        )

    def generate(self, system, data, schema):
        try:
            r = self.client.messages.create(
                model=self.model,
                max_tokens=OUTPUT,
                system=system,
                messages=[{"role": "user", "content": data}],
                service_tier="standard_only",
                inference_geo="global",
                output_config={
                    "effort": EFFORT,
                    "format": {"type": "json_schema", "schema": schema},
                },
            )
        except anthropic.APITimeoutError:
            raise Failure("timeout") from None
        except anthropic.APIError:
            raise Failure("model_unavailable") from None
        # A reply may open with thinking blocks. They are never stored, shown or parsed.
        said = [b for b in r.content if b.type not in ("thinking", "redacted_thinking")]
        check(r.stop_reason != "max_tokens", "output_limit")
        check(
            r.model == self.model
            and r.id
            and r.stop_reason == "end_turn"
            and len(said) == 1
            and said[0].type == "text"
            and not r.usage.cache_creation_input_tokens
            and not r.usage.cache_read_input_tokens,
            "invalid_provider_response",
        )
        return Usage(said[0].text, r.usage.input_tokens, r.usage.output_tokens)


def wire_schema(model):
    """Every field required. Bound complexity across supported model versions.

    A field that doesn't apply is sent as null, false or an empty list, which the Pydantic
    model accepts, so nothing downstream changes.
    """

    def tighten(x):
        if isinstance(x, dict):
            x = {k: tighten(v) for k, v in x.items() if k != "default"}
            if isinstance(x.get("properties"), dict):
                x["required"] = list(x["properties"])
            return x
        return [tighten(v) for v in x] if isinstance(x, list) else x

    return tighten(anthropic.transform_schema(model))


def configured():
    if os.getenv("SL_AI_LIVE") != "1":
        return None
    model = os.getenv("SL_AI_MODEL", "claude-sonnet-5-6")
    key = os.getenv("ANTHROPIC_API_KEY")
    if not key or model not in RATES or os.getenv("SL_AI_CONFIRMED_PRICES") != model:
        return None
    return Claude(model, key)


class Gateway:
    def __init__(
        self,
        store,
        provider: Provider | None,
        session_limit=1000000,
        daily_limit=3000000,
    ):
        self.store, self.provider = store, provider
        self.limits = session_limit, daily_limit
        self.run_limit = None
        self.mode = (
            provider.mode
            if provider
            else ("model_unavailable" if os.getenv("SL_AI_LIVE") == "1" else "offline")
        )
        with closing(store.connect()) as db:
            db.executescript("""
   CREATE TABLE IF NOT EXISTS ai_jobs(s TEXT,k TEXT,h TEXT,version INTEGER,status TEXT,result TEXT,PRIMARY KEY(s,k));
   CREATE TABLE IF NOT EXISTS ai_usage(s TEXT,k TEXT,day TEXT,model TEXT,role TEXT,cost INTEGER,inputs INTEGER,outputs INTEGER);
   """)

    def revision(self, sid, db):
        row = db.execute(
            "SELECT json_extract(body,'$.version') FROM workspace WHERE id=?",
            (sid,),
        ).fetchone()
        check(row, "unknown_session")
        return row[0]

    def start(self, s, k, h, v):
        with closing(self.store.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT h,status,result FROM ai_jobs WHERE s=? AND k=?", (s, k)
            ).fetchone()
            if old:
                check(old[0] == h, "key_reused")
                check(old[1] == "ok", old[1])
                return json.loads(old[2])
            db.execute(
                "INSERT INTO ai_jobs VALUES (?,?,?,?,'running',NULL)", (s, k, h, v)
            )
            db.commit()

    def finish(self, sid, k, status, result=None):
        s = digest(sid)
        with closing(self.store.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute(
                "SELECT status,version FROM ai_jobs WHERE s=? AND k=?", (s, k)
            ).fetchone()
            check(row and row[0] == "running", "cancelled")
            if status == "ok" and self.revision(sid, db) != row[1]:
                status, result = "stale", None
            db.execute(
                "UPDATE ai_jobs SET status=?,result=? WHERE s=? AND k=?",
                (status, json.dumps(result, ensure_ascii=False), s, k),
            )
            db.commit()
            if status == "stale":
                raise Failure("stale")

    def call(self, sid, k, role, system, payload, output):
        s = digest(sid)
        check(self.provider, self.mode)
        p = self.provider
        schema = wire_schema(output)
        data = json.dumps(clean(payload), ensure_ascii=False)
        size = len((system + data + json.dumps(schema)).encode()) + 8192
        check(size <= 64000, "context_limit")
        rates = getattr(p, "rates", None) or RATES[p.model]
        inp, out = rates
        ceiling = size * inp + OUTPUT * out
        with closing(self.store.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            state, v = db.execute(
                "SELECT status,version FROM ai_jobs WHERE s=? AND k=?", (s, k)
            ).fetchone()
            check(state == "running", "cancelled")
            check(self.revision(sid, db) == v, "stale")
            day = datetime.now(UTC).date().isoformat()
            used = db.execute(
                "SELECT coalesce(sum(cost) FILTER(WHERE s=?),0),coalesce(sum(cost) FILTER(WHERE day=?),0) FROM ai_usage",
                (s, day),
            ).fetchone()
            check(
                all(x + ceiling <= limit for x, limit in zip(used, self.limits)),
                "budget_exhausted",
            )
            if self.run_limit is not None:
                lifetime = db.execute("SELECT coalesce(sum(cost),0) FROM ai_usage").fetchone()[0]
                check(lifetime + ceiling <= self.run_limit, "budget_exhausted")
            n = db.execute(
                "INSERT INTO ai_usage VALUES(?,?,?,?,?,?,NULL,NULL)",
                (s, k, day, p.model, role, ceiling),
            ).lastrowid
            db.commit()
        answer = p.generate(system, data, schema)
        check(
            (0 < answer.incoming <= size or rates == (0, 0))
            and 0 <= answer.outgoing <= OUTPUT,
            "invalid_usage",
        )
        with closing(self.store.connect()) as db:
            db.execute(
                "UPDATE ai_usage SET cost=?,inputs=?,outputs=? WHERE rowid=?",
                (
                    answer.incoming * inp + answer.outgoing * out,
                    answer.incoming,
                    answer.outgoing,
                    n,
                ),
            )
        try:
            return output.model_validate_json(answer.text)
        except ValidationError:
            raise Failure("invalid_output") from None
