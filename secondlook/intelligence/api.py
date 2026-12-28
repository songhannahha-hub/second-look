"""Narrow application surface. Do not mount the trusted command router here."""

import json
import os
from contextlib import closing
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, Header
from fastapi.responses import JSONResponse
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..commerce.api import Store
from ..commerce.changes import Blocked
from ..commerce.commands import Command
from ..commerce.models import Amount, Model, Text
from ..commerce.proposals import Proposal, validate
from .assistant import ask
from .guard import same_origin
from .provider import UNAVAILABLE, Failure, Gateway, check, configured, digest
from .reader import read
from .writer import compose


class Request(Model):
    key: Text
    expected: Amount
    chat: Text


class Job(Request):
    action: Literal[
        "read",
        "reread",
        "respond",
        "generate",
        "regenerate",
        "shorten",
        "friendlier",
        "professional",
        "more_concise",
        "translate",
        "explain",
        "ask",
    ]
    question: Text | None = None


class NewChat(Request):
    name: Text


class Input(Request):
    text: Text
    reply_to_offer: Amount | None = None


class Review(Request):
    proposal_key: Text


class Service:
    def __init__(self, gateway):
        self.private_history = None
        self.g = gateway
        self.store = gateway.store
        # The desk supplies how the two sides address each other and what was last heard.
        self.context = lambda sid, chat, w: (None, None)

    def history(self, sid, chat):
        with closing(self.store.connect()) as db:
            rows = db.execute(
                """SELECT result FROM ai_jobs WHERE s=? AND status='ok'
    AND json_extract(result,'$.chat')=? ORDER BY rowid DESC LIMIT 60""",
                (sid, chat),
            )
            return [json.loads(row[0]) for row in rows][::-1]

    def run(self, sid, j):
        w = self.store.read(sid)
        check(j.expected == w.version, "stale")
        check(j.chat in w.chats, "unknown_chat")
        s = digest(sid)
        k = j.key
        cached = self.g.start(s, k, digest(j.model_dump_json()), w.version)
        if cached:
            return cached

        def call(*args):
            return self.g.call(sid, k, *args)

        try:
            c = w.chats[j.chat]
            history = self.history(s, j.chat)
            current = [x for x in history if x["version"] == w.version]
            prev = next((x["reply"] for x in reversed(current) if "reply" in x), None)
            result = {
                "key": k,
                "version": w.version,
                "chat": j.chat,
                "mode": self.g.mode,
            }
            latest = next(
                (
                    x["interpretation"]
                    for x in reversed(current)
                    if "interpretation" in x
                ),
                None,
            )
            if j.action == "ask":
                check(j.question, "missing_question")
                dialogue = [
                    {
                        name: x["private"][name]
                        for name in ("version", "question", "answer", "route")
                    }
                    for x in history
                    if "private" in x
                ][-16:]
                if self.private_history is not None:
                    dialogue = self.private_history(sid, j.chat)
                result["private"] = ask(call, w, c, j.question, dialogue, latest)
            elif j.action in ("translate", "explain"):
                check(prev, "no_current_reply")
                result["reply"] = prev
            else:
                reading = latest
                if c.pending:
                    if not reading or j.action == "reread":
                        reading, candidate = read(call, w, j.chat)
                    elif reading["valid"]:
                        candidate = self.preview(w, j.chat, reading)
                    else:
                        candidate = w
                    result["interpretation"] = reading
                else:
                    check(j.action not in ("read", "reread"), "no_pending_message")
                    candidate = w
                if j.action not in ("read", "reread"):
                    voice, heard = self.context(sid, j.chat, w)
                    result["reply"] = compose(
                        call,
                        candidate,
                        candidate.chats[j.chat],
                        reading["analysis"] if reading else heard,
                        j.action,
                        prev,
                        voice,
                    )
            result = json.loads(json.dumps(result, ensure_ascii=False))
            self.g.finish(sid, k, "ok", result)
            return result
        except (Failure, ValidationError, Blocked) as exc:
            reason = (
                exc.args[0] if isinstance(exc, Failure) else "clarification_required"
            )
            if reason not in ("cancelled", "stale") or self.running(s, k):
                self.g.finish(sid, k, reason)
            raise Failure(reason) from None

    def running(self, s, k):
        with closing(self.store.connect()) as db:
            return (
                db.execute(
                    "SELECT status FROM ai_jobs WHERE s=? AND k=?", (s, k)
                ).fetchone()[0]
                == "running"
            )

    @staticmethod
    def preview(w, chat, reading):
        from ..commerce.engine import transition

        return transition(
            w,
            Command(
                key="preview",
                expected=w.version,
                chat=chat,
                action={"kind": "interpret", "reading": reading["proposal"]["reading"]},
            ),
        )


def create_app(
    path=".local/intelligence.sqlite",
    provider=None,
    session_limit=None,
    daily_limit=None,
):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    store = Store(path)
    g = Gateway(
        store,
        provider if provider is not None else configured(),
        session_limit
        if session_limit is not None
        else int(os.getenv("SL_AI_SESSION_MICRO", "1000000")),
        daily_limit
        if daily_limit is not None
        else int(os.getenv("SL_AI_DAILY_MICRO", "3000000")),
    )
    service = Service(g)
    app = FastAPI(title="Second Look intelligence", version="1.0")
    app.state.service = service
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1", "testserver"]
    )
    same_origin(app, "/ai/")

    @app.get("/ai/budget")
    def budget():
        return {"mode": g.mode, "account": g.account.summary() if g.account else None}

    @app.exception_handler(Failure)
    async def failure(_, exc):
        code = str(exc)
        return JSONResponse(
            {
                "code": code,
                "mode": code
                if code in ("offline", "budget_exhausted", "model_unavailable")
                else g.mode,
            },
            status_code=429
            if code == "budget_exhausted"
            else 503
            if code in UNAVAILABLE
            else 409,
        )

    @app.exception_handler(Blocked)
    async def blocked(_, exc):
        return JSONResponse({"code": "blocked", "detail": str(exc)}, 409)

    @app.get("/ai/status")
    def status():
        return {
            "mode": g.mode,
            "model": g.provider.model if g.provider else None,
            "recorded_examples": False,
        }

    @app.get("/ai/usage")
    def usage(x_session: str = Header()):
        store.read(x_session)
        with closing(store.connect()) as db:
            calls, inputs, outputs, cost = db.execute(
                "SELECT count(*),coalesce(sum(inputs),0),coalesce(sum(outputs),0),coalesce(sum(cost),0) FROM ai_usage WHERE s=?",
                (digest(x_session),),
            ).fetchone()
        return {
            "calls": calls,
            "input_tokens": inputs,
            "output_tokens": outputs,
            "charged_or_held_micro_usd": cost,
            "session_limit": g.limits[0],
        }

    @app.post("/ai/sessions")
    def start():
        return {"session": store.create(), "version": 0, "mode": g.mode}

    @app.post("/ai/chats")
    def open_chat(x: NewChat, x_session: str = Header()):
        w = store.run(
            x_session,
            Command(
                key=x.key,
                expected=x.expected,
                chat=x.chat,
                action={"kind": "open", "customer": {"name": x.name, "id": x.chat}},
            ),
        )
        return {"version": w.version, "chat": x.chat}

    @app.post("/ai/messages")
    def message(x: Input, x_session: str = Header()):
        w = store.run(
            x_session,
            Command(
                key=x.key,
                expected=x.expected,
                chat=x.chat,
                action={
                    "kind": "customer",
                    "text": x.text,
                    "reply_to_offer": x.reply_to_offer,
                },
            ),
        )
        return {"version": w.version, "pending": w.chats[x.chat].pending}

    @app.post("/ai/jobs")
    def job(x: Job, x_session: str = Header()):
        return service.run(x_session, x)

    @app.delete("/ai/jobs/{key}")
    def cancel(key: str, x_session: str = Header()):
        store.read(x_session)
        g.finish(x_session, key, "cancelled")
        return {"status": "cancelled"}

    @app.get("/ai/chats/{chat}")
    def detail(chat: str, x_session: str = Header()):
        w = store.read(x_session)
        check(chat in w.chats, "unknown_chat")
        c = w.chats[chat]
        return {
            "version": w.version,
            "order": c.order,
            "messages": c.messages,
            "draft": c.draft,
            "pending": c.pending,
            "questions": c.questions,
            "preferences": c.preferences,
            "conditions": c.conditions,
            "current_offer": c.current,
            "merchant_only_history": service.history(digest(x_session), chat),
        }

    @app.post("/ai/review")
    def accept(x: Review, x_session: str = Header()):
        w = store.read(x_session)
        with closing(store.connect()) as db:
            row = db.execute(
                "SELECT result FROM ai_jobs WHERE s=? AND k=? AND status='ok'",
                (digest(x_session), x.proposal_key),
            ).fetchone()
        check(row, "unknown_proposal")
        res = json.loads(row[0])
        item = res.get("interpretation", {})
        check(
            res["chat"] == x.chat
            and res["version"] == x.expected
            and item.get("valid"),
            "review_required",
        )
        proposal = Proposal.model_validate(item["proposal"])
        if w.version == x.expected:
            validate(w, proposal)
        state = store.run(
            x_session,
            Command(
                key=x.key,
                expected=x.expected,
                chat=x.chat,
                action={"kind": "interpret", "reading": proposal.reading},
            ),
        )
        return {"version": state.version, "order": state.chats[x.chat].order}

    return app
