"""Structured Messages API and durable spending reservations. No SDK retries."""

import json
import math
import os
import re
import time
from contextlib import closing
from dataclasses import dataclass, field
from datetime import UTC, datetime
from hashlib import sha256
from typing import Protocol

import anthropic
from pydantic import BaseModel, ValidationError

from .account import Account, Exceeded, shared

# Standard global prices in USD per million tokens, which is also micro-USD per token.
# Checked against the provider's pricing page on 28 December 2026.
RATES = {"claude-sonnet-5-6": (2, 10), "claude-sonnet-5-5": (2, 10), "claude-haiku-5-5": (0.1, 0.5)}
# Five-minute prompt cache: (write, read). Models without an entry never use caching.
CACHE = {"claude-sonnet-5-6": (2.5, 0.1), "claude-haiku-5-5": (0.125, 0.01)}
ROLES = ("reader", "writer", "planner", "assistant")
# Current Sonnet models always think, and thinking counts toward this limit and is billed as output.
OUTPUT = 6000
EFFORT = "low"
# The provider may spend up to 180 seconds compiling a schema it hasn't seen.
FIRST_CALL, LATER_CALLS = 200.0, 60.0
# Causes that will fail again until a person changes something. Never keep calling after one.
FATAL = ("key_rejected", "credit_exhausted", "schema_rejected", "bad_request")
# The provider answered without doing any work, so nothing is billed.
UNBILLED = (*FATAL, "rate_limited", "overloaded")
# The service can't answer now. Nothing changed, and the work can be done by hand.
UNAVAILABLE = ("offline", "not_recorded", "model_unavailable", "timeout", "connection_failed", "server_error", *UNBILLED)


class Failure(Exception):
    """A stable code for the caller. Technical details stay on the server."""

    def __init__(self, code, usage=None, **detail):
        super().__init__(code)
        self.usage, self.detail = usage, detail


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
    cache_write: int = 0
    cache_read: int = 0
    detail: dict = field(default_factory=dict)


class Provider(Protocol):
    mode: str
    model: str

    def generate(self, system: str, data: str, schema: dict) -> Usage: ...


def cause(exc):
    """Why a call failed, as one code a person can act on."""
    if isinstance(exc, anthropic.APITimeoutError):
        return "timeout"
    if not isinstance(exc, anthropic.APIStatusError):
        return "connection_failed"
    body = exc.body if isinstance(exc.body, dict) else {}
    error = body.get("error") if isinstance(body.get("error"), dict) else {}
    kind, said = str(error.get("type", "")), str(error.get("message", "")).lower()
    if exc.status_code == 402 or kind == "billing_error" or "credit balance" in said:
        return "credit_exhausted"
    if exc.status_code in (401, 403):
        return "key_rejected"
    if exc.status_code == 429:
        return "rate_limited"
    if exc.status_code in (503, 529) or kind == "overloaded_error":
        return "overloaded"
    if 400 <= exc.status_code < 500:
        return "schema_rejected" if "schema" in said or "output_config" in said else "bad_request"
    return "server_error"


class Claude:
    """`models` can name a different model for each role. The key is never stored on this object."""

    def __init__(self, model, key, http=None, models=None, cache=False):
        self.models = {r: (models or {}).get(r) or model for r in ROLES}
        for m in {model, *self.models.values()} - {"none"}:
            check(m in RATES, "model_unavailable")
        self.model, self.cache = model, cache
        self.mode = "mock" if http else "live"
        self.seen = set()
        self.client = anthropic.Anthropic(
            api_key=key,
            base_url="https://api.anthropic.com",
            max_retries=0,
            timeout=LATER_CALLS,
            http_client=http,
        )

    def generate(self, system, data, schema, model=None):
        model = model or self.model
        shape = (model, digest(json.dumps(schema)))
        block = system
        if self.cache and model in CACHE:
            block = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        try:
            r = self.client.messages.create(
                model=model,
                max_tokens=OUTPUT,
                system=block,
                messages=[{"role": "user", "content": data}],
                service_tier="standard_only",
                inference_geo="global",
                timeout=LATER_CALLS if shape in self.seen else FIRST_CALL,
                output_config={
                    "effort": EFFORT,
                    "format": {"type": "json_schema", "schema": schema},
                },
            )
        except anthropic.APIError as exc:
            status = getattr(exc, "status_code", None)
            raise Failure(cause(exc), http=status, request_id=getattr(exc, "request_id", None)) from None
        self.seen.add(shape)
        # A reply may open with thinking blocks. They are never stored, shown or parsed.
        said = [b for b in r.content if b.type not in ("thinking", "redacted_thinking")]
        text = said[0].text if len(said) == 1 and said[0].type == "text" else ""
        usage = Usage(
            text,
            r.usage.input_tokens,
            r.usage.output_tokens,
            r.usage.cache_creation_input_tokens or 0,
            r.usage.cache_read_input_tokens or 0,
            {"http": 200, "request_id": getattr(r, "_request_id", None), "stop": r.stop_reason},
        )
        # Every one of these replies was billed, so the usage travels with the failure.
        for ok, code in (
            (r.stop_reason != "max_tokens", "output_limit"),
            (r.stop_reason != "refusal", "refused"),
            (r.model == model and r.id and r.stop_reason == "end_turn" and text, "invalid_provider_response"),
        ):
            if not ok:
                raise Failure(code, usage=usage, **usage.detail)
        return usage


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


def routing():
    """SL_AI_MODEL for every role, or SL_AI_MODEL_READER and so on for one of them.

    "none" for the writer keeps its sentences on the plain templates, with no call at all.
    """
    model = os.getenv("SL_AI_MODEL", "claude-sonnet-5-6")
    models = {r: os.getenv(f"SL_AI_MODEL_{r.upper()}") or model for r in ROLES}
    return model, models


def configured():
    if recorded := os.getenv("SL_AI_REPLAY"):
        # Replies saved from an earlier run. Free, and labelled as recorded wherever they appear.
        from .replay import Recorded

        return Recorded(*recorded.split(os.pathsep))
    if os.getenv("SL_AI_LIVE") != "1":
        return None
    model, models = routing()
    key = os.getenv("ANTHROPIC_API_KEY")
    used = {model, *models.values()} - {"none"}
    confirmed = {x.strip() for x in os.getenv("SL_AI_CONFIRMED_PRICES", "").split(",")}
    if not key or not used <= set(RATES) or not used <= confirmed:
        return None
    if "none" in {v for k, v in models.items() if k != "writer"}:
        return None
    return Claude(model, key, models=models, cache=os.getenv("SL_AI_CACHE") == "1")


class Gateway:
    def __init__(
        self,
        store,
        provider: Provider | None,
        session_limit=1000000,
        daily_limit=3000000,
        account=None,
    ):
        self.store, self.provider = store, provider
        self.limits = session_limit, daily_limit
        self.run_limit = None
        self.recorder = None  # called with one private record per call
        self.mode = (
            provider.mode
            if provider
            else ("model_unavailable" if os.getenv("SL_AI_LIVE") == "1" else "offline")
        )
        if account is None and store.path != ":memory:":
            # Real spending goes to one shared file. Mock spending stays beside its own database.
            live = self.mode == "live"
            account = Account(shared() if live else str(store.path) + ".account", strict=live)
        self.account = account
        if folder := os.getenv("SL_AI_RECORD"):
            from .replay import Recorder

            self.recorder = Recorder(folder)
        with closing(store.connect()) as db:
            db.executescript("""
   CREATE TABLE IF NOT EXISTS ai_jobs(s TEXT,k TEXT,h TEXT,version INTEGER,status TEXT,result TEXT,PRIMARY KEY(s,k));
   CREATE TABLE IF NOT EXISTS ai_usage(s TEXT,k TEXT,day TEXT,model TEXT,role TEXT,cost INTEGER,inputs INTEGER,outputs INTEGER);
   CREATE TABLE IF NOT EXISTS ai_call(id INTEGER PRIMARY KEY,state TEXT,code TEXT,http INTEGER,request_id TEXT,stop TEXT,latency_ms INTEGER,cache_write INTEGER,cache_read INTEGER);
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

    def route(self, role):
        """The model for this role, and whether the provider can be told."""
        models = getattr(self.provider, "models", None)
        return (models[role], True) if models else (self.provider.model, False)

    def call(self, sid, k, role, system, payload, output):
        """Reserve the worst case, send once, settle what was really used, keep a private record."""
        s = digest(sid)
        check(self.provider, self.mode)
        p = self.provider
        model, routed = self.route(role)
        check(model != "none", "no_model_for_role")
        schema = wire_schema(output)
        data = json.dumps(clean(payload), ensure_ascii=False)
        size = len((system + data + json.dumps(schema)).encode()) + 8192
        check(size <= 64000, "context_limit")
        inp, out = getattr(p, "rates", None) or RATES[model]
        write, read = CACHE.get(model, (inp, inp)) if getattr(p, "cache", False) else (inp, inp)
        ceiling = math.ceil(size * max(inp, write) + OUTPUT * out)
        free = not ceiling
        hold = None
        with closing(self.store.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            state, v = db.execute(
                "SELECT status,version FROM ai_jobs WHERE s=? AND k=?", (s, k)
            ).fetchone()
            check(state == "running", "cancelled")
            check(self.revision(sid, db) == v, "stale")
            day = datetime.now(UTC).date().isoformat()
            used = db.execute(
                "SELECT coalesce(sum(cost) FILTER(WHERE s=?),0),coalesce(sum(cost) FILTER(WHERE day=?),0),coalesce(sum(cost),0) FROM ai_usage",
                (s, day),
            ).fetchone()
            limits = (*self.limits, math.inf if self.run_limit is None else self.run_limit)
            check(
                all(x + ceiling <= limit for x, limit in zip(used, limits)),
                "budget_exhausted",
            )
            if self.account and not free:
                # Taken last, while this database is locked, so a refusal leaves no trace in either.
                try:
                    hold = self.account.reserve(model, role, ceiling)
                except Exceeded:
                    raise Failure("budget_exhausted") from None
            n = db.execute(
                "INSERT INTO ai_usage(s,k,day,model,role,cost) VALUES(?,?,?,?,?,?)",
                (s, k, day, model, role, ceiling),
            ).lastrowid
            db.execute("INSERT OR REPLACE INTO ai_call(id,state) VALUES(?,'held')", (n,))
            db.commit()

        def settle(cost, state, u=None, code=None, detail=None, ms=None):
            detail = detail or {}
            if hold is not None and state != "held":
                self.account.settle(hold, cost, state)
            with closing(self.store.connect()) as db:
                db.execute(
                    "UPDATE ai_usage SET cost=?,inputs=?,outputs=? WHERE rowid=?",
                    (cost, u and u.incoming + u.cache_write + u.cache_read, u and u.outgoing, n),
                )
                db.execute(
                    "UPDATE ai_call SET state=?,code=?,http=?,request_id=?,stop=?,latency_ms=?,cache_write=?,cache_read=? WHERE id=?",
                    (state, code or "ok", detail.get("http"), detail.get("request_id"), detail.get("stop"), ms, u and u.cache_write, u and u.cache_read, n),
                )

        def price(u):
            return math.ceil(round(u.incoming * inp + u.cache_write * write + u.cache_read * read + u.outgoing * out, 6))

        record = {
            "at": datetime.now(UTC).isoformat(), "session": s, "job": k, "role": role, "model": model, "mode": p.mode,
            "system": system, "data": data, "schema": schema, "request": request_id(system, data, schema),
            "reserved": ceiling,
        }  # fmt: skip
        started = time.perf_counter()
        answer, failure, parsed = None, None, None
        try:
            answer = p.generate(system, data, schema, model=model) if routed else p.generate(system, data, schema)
        except Failure as exc:
            answer, failure = exc.usage, exc
        ms = round((time.perf_counter() - started) * 1000)
        code = str(failure) if failure else None
        detail = (failure.detail if failure else answer.detail) or {}
        if answer is not None:
            cost, state = price(answer), "settled"
            total = answer.incoming + answer.cache_write + answer.cache_read
            if failure is None and not (
                (0 < total <= size or (inp, out) == (0, 0)) and 0 <= answer.outgoing <= OUTPUT
            ):
                failure = Failure("invalid_usage")
                code = "invalid_usage"
        elif code in UNBILLED:
            cost, state = 0, "not_billed"
        else:
            cost, state = ceiling, "held"  # it may have been billed, so the worst case stays
        settle(cost, state, answer, code, detail, ms)
        if failure is None:
            try:
                parsed = output.model_validate_json(answer.text)
            except ValidationError:
                failure, code = Failure("invalid_output"), "invalid_output"
                with closing(self.store.connect()) as db:
                    db.execute("UPDATE ai_call SET code=? WHERE id=?", (code, n))
        if self.recorder:
            self.recorder({
                **record, "raw": answer.text if answer else None, "code": code or "ok", "state": state, "cost": cost,
                "latency_ms": ms, **{x: detail.get(x) for x in ("http", "request_id", "stop")},
                "usage": None if answer is None else {"input": answer.incoming, "output": answer.outgoing, "cache_write": answer.cache_write, "cache_read": answer.cache_read},
            })  # fmt: skip
        if failure is not None:
            raise failure
        return parsed


def request_id(system, data, schema):
    """The same request always has the same name, whichever model answers it."""
    return digest(json.dumps([system, data, schema], ensure_ascii=False, sort_keys=True))[:32]
