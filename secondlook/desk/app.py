"""Local merchant desk: the React interface and its narrow JSON API, on one origin.

The browser can ask for actions. It cannot send prices, totals, offer wording, stock levels for
other shops, or an approval state. Every write names the version it was based on.
"""

import os
import re
import socket
from datetime import date
from pathlib import Path
from typing import Literal

from fastapi import Cookie, FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field, ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from ..commerce.changes import Blocked
from ..commerce.models import Amount, Change, Condition, ConditionKind, Model, Text
from ..commerce.wording import Voice
from ..intelligence.guard import same_origin
from ..intelligence.provider import UNAVAILABLE, Failure
from .service import CUE_TEXT, Added, Cue, Desk, DraftConflict, LineEdit, ManualReading

STATIC = Path(__file__).with_name("static")
COOKIE = "second_look_desk"
Key = Field(min_length=8, max_length=80, pattern=r"^[\w:-]+$")


class Write(Model):
    key: str = Key
    expected: Amount


class Said(Write):
    text: Text


class Outgoing(Said):
    elsewhere: bool = False


class Past(Model):
    author: Literal["customer", "merchant"]
    text: Text


class NewChat(Write):
    name: str = Field(min_length=1, max_length=80)
    voice: Voice
    messages: list[Past] = Field(default=[], max_length=60)


class Style(Write):
    style: Literal["default", "short", "friendly", "formal"] = "default"


class Decision(Write):
    decision: Literal["apply", "accept", "refuse"]
    acknowledge: bool = False


class ManualBody(Write):
    lines: list[LineEdit] | None = Field(default=None, max_length=60)
    questions: list[Text] = Field(default=[], max_length=12)
    conditions: list[Condition] = Field(default=[], max_length=6)
    released: list[ConditionKind] = []
    area: Text | None = None
    split: bool = False
    cancel: bool = False
    withdraws: bool = False
    acknowledge: bool = False


class Correct(Write):
    line: LineEdit


class SendOffer(Write):
    option: str = Field(pattern=r"^[0-9a-f]{20}$")


class Grant(Write):
    pay: Literal["all", "extra", "none"]


class Act(Write):
    kind: Literal["undo", "confirm", "reject_change", "reject_reading", "reopen", "accept_change"]


class CancelBody(Write):
    accept: bool


class Workshop(Write):
    batch: Text
    ready: date | None
    source: str = Field(default="Workshop", min_length=1, max_length=80)


class Days(Write):
    area: Text
    days: list[date] = Field(min_length=1, max_length=14)
    source: str = Field(default="Courier", min_length=1, max_length=80)


class Count(Write):
    sku: Text
    available: Amount


class QuestionRef(Write):
    question: Amount


class DraftBody(Model):
    text: str = Field(max_length=2000)
    revision: Amount


class SettleBody(Write):
    message: Amount
    acknowledge: bool = False


class Ask(Write):
    question: Text


class Trial(Write):
    line: Text
    quantity: int = Field(strict=True, gt=0, le=100000)
    color: Text | None = None
    size: Text | None = None


def create_app(path=".local/desk.sqlite", provider="auto", **limits):
    desk = Desk(path, provider, **limits)
    app = FastAPI(title="Second Look desk", version="6.0", docs_url="/desk/docs", redoc_url=None, openapi_url="/desk/openapi.json")
    app.state.desk = desk
    hosts = ["localhost", "127.0.0.1", "testserver"]
    if preview := os.getenv("CODEX_PREVIEW_HOST"):
        # The preview proxy can address the listener by its internal host or IP.
        # Recompute on wake, as the container addresses can change.
        hosts.extend([preview, socket.gethostname()])
        hosts.extend(socket.gethostbyname_ex(socket.gethostname())[2])
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=hosts)

    same_origin(app, "/desk/api")

    @app.get("/", include_in_schema=False)
    def home():
        return RedirectResponse("/desk/")

    @app.middleware("http")
    async def headers(request, call_next):
        r = await call_next(request)
        r.headers["X-Content-Type-Options"] = "nosniff"
        r.headers["Referrer-Policy"] = "no-referrer"
        r.headers["X-Frame-Options"] = "DENY"
        if not request.url.path.startswith("/desk/docs"):
            r.headers["Content-Security-Policy"] = "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
        if request.url.path.startswith("/desk/api"):
            r.headers["Cache-Control"] = "no-store"
        return r

    @app.exception_handler(Failure)
    async def failure(_, exc):
        code = str(exc)
        status = 429 if code == "budget_exhausted" else 503 if code in UNAVAILABLE else 409
        return JSONResponse({"code": code}, status)

    @app.exception_handler(Blocked)
    async def blocked(_, exc):
        body = {"code": "blocked", "detail": str(exc)}
        if str(exc).startswith("STALE"):
            body["code"] = "stale"
        elif isinstance(exc, Added):
            body.update(code="added", words=exc.words)
        elif isinstance(exc, Cue):
            body.update(code="cue", cues=[CUE_TEXT[k] for k in exc.found])
        elif isinstance(exc, DraftConflict):
            body["code"] = "draft_conflict"
        return JSONResponse(body, 409)

    @app.exception_handler(ValidationError)
    async def invalid(_, exc):
        return JSONResponse({"code": "blocked", "detail": "That change is not possible"}, 409)

    def session(sid):
        if not sid:
            raise HTTPException(401, "No session")
        desk.store.read(sid)
        return sid

    def known(sid, chat):
        session(sid)
        if chat not in desk.store.read(sid).chats:
            raise HTTPException(404, "Unknown conversation")
        return sid

    api = "/desk/api"
    Sid = Cookie(default=None, alias=COOKIE)

    @app.post(api + "/session")
    def begin(response: Response, fresh: bool = False, sid: str | None = Sid):
        """Resume the saved conversations, or start the fictional shop again."""
        try:
            if sid and not fresh:
                desk.store.read(sid)
                return desk.view(sid)
        except HTTPException:
            pass
        sid = desk.start()
        response.set_cookie(COOKIE, sid, httponly=True, samesite="strict", secure=bool(os.getenv("CODEX_PREVIEW_HOST")), max_age=60 * 60 * 24 * 30, path="/desk")
        return desk.view(sid)

    @app.get(api + "/view")
    def view(chat: str | None = None, sid: str | None = Sid):
        return desk.view(session(sid), chat)

    @app.get(api + "/search")
    def search(q: str = "", sid: str | None = Sid):
        return {"hits": desk.search(session(sid), q[:200])}

    @app.get(api + "/usage")
    def usage(sid: str | None = Sid):
        session(sid)
        from ..intelligence.provider import digest

        n, i, o, cost = desk.q("SELECT count(*),coalesce(sum(inputs),0),coalesce(sum(outputs),0),coalesce(sum(cost),0) FROM ai_usage WHERE s=?", digest(sid))[0]
        return {"calls": n, "input_tokens": i, "output_tokens": o, "charged_or_held_micro_usd": cost, "session_limit": desk.gateway.limits[0]}

    @app.get(api + "/budget")
    def budget(sid: str | None = Sid):
        """What this preview may still spend, whatever the session, day or server restart."""
        session(sid)
        g = desk.gateway
        return {"mode": g.mode, "account": g.account.summary() if g.account else None, "session_limit": g.limits[0], "daily_limit": g.limits[1]}

    @app.post(api + "/chats")
    def new_chat(x: NewChat, sid: str | None = Sid):
        session(sid)
        chat = "c-" + re.sub(r"[^\w-]", "", x.key)[:40]
        w = desk.open(sid, chat, x.name, x.voice.model_dump(), x.expected, x.key, "pasted" if x.messages else "new")
        for i, m in enumerate(x.messages):
            if m.author == "customer":
                w = desk.receive(sid, chat, m.text, w.version, f"{x.key}:{i}")
            else:
                w = desk.run(sid, chat, {"kind": "sent", "text": m.text}, w.version, f"{x.key}:{i}")
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/seen")
    def seen(chat: str, sid: str | None = Sid):
        known(sid, chat)
        desk.mark_seen(sid, chat, len(desk.store.read(sid).chats[chat].messages))
        return desk.view(sid, chat)

    @app.put(api + "/chats/{chat}/draft")
    def draft(chat: str, x: DraftBody, sid: str | None = Sid):
        return desk.draft(known(sid, chat), chat, x.text, x.revision)

    @app.post(api + "/chats/{chat}/customer")
    def customer(chat: str, x: Said, sid: str | None = Sid):
        """Simulated incoming message. A real channel adapter would call the same method."""
        w = desk.receive(known(sid, chat), chat, x.text, x.expected, x.key)
        desk.mark_seen(sid, chat, len(w.chats[chat].messages))  # typed in the open conversation
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/read")
    def read(chat: str, x: Write, sid: str | None = Sid):
        out = desk.read(known(sid, chat), chat, x.expected, x.key)
        return {**out, "view": desk.view(sid, chat)}

    @app.post(api + "/chats/{chat}/decide")
    def decide(chat: str, x: Decision, sid: str | None = Sid):
        desk.decide(known(sid, chat), chat, x.decision, x.expected, x.key, x.acknowledge)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/manual")
    def manual(chat: str, x: ManualBody, sid: str | None = Sid):
        body = ManualReading.model_validate(x.model_dump(exclude={"key", "expected"}))
        desk.manual(known(sid, chat), chat, body, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/reply")
    def reply(chat: str, x: Style, sid: str | None = Sid):
        desk.compose(known(sid, chat), chat, x.style, x.expected, x.key)
        return desk.view(sid, chat)

    @app.delete(api + "/jobs/{key}")
    def cancel_job(key: str, sid: str | None = Sid):
        desk.gateway.finish(session(sid), key, "cancelled")
        return {"status": "cancelled"}

    @app.post(api + "/chats/{chat}/send")
    def send(chat: str, x: Outgoing, sid: str | None = Sid):
        desk.send(known(sid, chat), chat, x.text, x.expected, x.key, x.elsewhere)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/offer")
    def offer(chat: str, x: SendOffer, sid: str | None = Sid):
        desk.offer(known(sid, chat), chat, x.option, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/correct")
    def correct(chat: str, x: Correct, sid: str | None = Sid):
        desk.correct(known(sid, chat), chat, x.line, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/act")
    def act(chat: str, x: Act, sid: str | None = Sid):
        known(sid, chat)
        if x.kind == "accept_change":
            # Accepting only lets new terms be written. The customer still has to agree to them.
            w = desk.store.read(sid)
            if w.version != x.expected:
                raise Blocked("STALE: reload workspace")
            desk.note(sid, chat, w.version, "change_accepted")
        else:
            desk.run(sid, chat, {"kind": x.kind}, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/cancel")
    def cancel(chat: str, x: CancelBody, sid: str | None = Sid):
        desk.run(known(sid, chat), chat, {"kind": "cancel", "accept": x.accept}, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/support")
    def support(chat: str, x: Said, sid: str | None = Sid):
        desk.run(known(sid, chat), chat, {"kind": "close_support", "note": x.text}, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/answered")
    def answered(chat: str, x: QuestionRef, sid: str | None = Sid):
        desk.run(known(sid, chat), chat, {"kind": "answered", "question": x.question}, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/settle")
    def settle(chat: str, x: SettleBody, sid: str | None = Sid):
        desk.settle(known(sid, chat), chat, x.message, x.expected, x.key, x.acknowledge)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/vouch")
    def vouch(chat: str, x: Said, sid: str | None = Sid):
        desk.run(known(sid, chat), chat, {"kind": "vouch", "text": x.text}, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/grant")
    def grant(chat: str, x: Grant, sid: str | None = Sid):
        desk.run(known(sid, chat), chat, {"kind": "grant", "pay": x.pay}, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/document")
    def document(chat: str, x: Said, sid: str | None = Sid):
        """The merchant attests a revised signed order that allows more than one delivery."""
        desk.run(known(sid, chat), chat, {"kind": "signed_po", "text": x.text, "terms": {"single": False}}, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/workshop")
    def workshop(chat: str, x: Workshop, sid: str | None = Sid):
        desk.run(known(sid, chat), chat, {"kind": "workshop", "batch": x.batch, "ready": x.ready, "unavailable": False, "source": x.source}, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/courier")
    def courier(chat: str, x: Days, sid: str | None = Sid):
        desk.courier(known(sid, chat), chat, x.area, x.days, x.source, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/stock")
    def stock(chat: str, x: Count, sid: str | None = Sid):
        desk.run(known(sid, chat), chat, {"kind": "stock", "sku": x.sku, "available": x.available, "source": "Stock count"}, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/ask")
    def ask(chat: str, x: Ask, sid: str | None = Sid):
        desk.ask(known(sid, chat), chat, x.question, x.expected, x.key)
        return desk.view(sid, chat)

    @app.post(api + "/chats/{chat}/trial")
    def trial(chat: str, x: Trial, sid: str | None = Sid):
        """Private calculator. Works without a model and never writes to the order."""
        desk.try_transfer(known(sid, chat), chat, x.line, x.quantity, x.color, x.size, x.expected, x.key)
        return desk.view(sid, chat)

    if STATIC.exists():
        app.mount("/desk", StaticFiles(directory=STATIC, html=True), name="desk")
    return app
