"""Standalone local synthetic API. One SQLite transaction per command."""

import sqlite3
import unicodedata
from contextlib import closing
from datetime import UTC, datetime
from secrets import token_urlsafe

from fastapi import FastAPI, Header, HTTPException
from pydantic import ValidationError
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .changes import Blocked, require
from .commands import Command
from .engine import transition, view
from .fulfillment import Review, review
from .models import Condition, Conversation, Model, Order, Revision, Shop, Workspace
from .proposals import Preview, Proposal, validate
from .shop import demo


def fold(text):
    return "".join(
        ch
        for ch in unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
        if not unicodedata.combining(ch)
    )


class ConditionState(Model):
    requirement: Condition
    status: str


class Detail(Model):
    version: int
    conversation: Conversation
    order: Order
    review: Review
    can_confirm: bool
    status: str
    reply_state: str
    proposed_change: bool
    condition_status: list[ConditionState]
    cancellation_fallback: bool


class Store:
    def __init__(self, path):
        self.path = path
        with closing(self.connect()) as db:
            db.executescript("""
    CREATE TABLE IF NOT EXISTS workspace(id TEXT PRIMARY KEY, body TEXT NOT NULL);
    CREATE TABLE IF NOT EXISTS event(session TEXT, key TEXT, revision INTEGER, command TEXT, at TEXT, result TEXT,
       PRIMARY KEY(session,key), UNIQUE(session,revision));
   """)

    def connect(self):
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    def create(self, initial=None):
        sid = token_urlsafe(32)
        with closing(self.connect()) as db:
            db.execute(
                "INSERT INTO workspace VALUES (?,?)",
                (sid, (initial or demo()).model_dump_json()),
            )
        return sid

    def read(self, sid, db=None):
        if db is None:
            with closing(self.connect()) as con:
                return self.read(sid, con)
        row = db.execute("SELECT body FROM workspace WHERE id=?", (sid,)).fetchone()
        if not row:
            raise HTTPException(401, "Unknown session")
        return Workspace.model_validate_json(row[0])

    def run(self, sid, command):
        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            old = db.execute(
                "SELECT command,result FROM event WHERE session=? AND key=?",
                (sid, command.key),
            ).fetchone()
            body = command.model_dump_json()
            if old:
                require(body == old[0], "KEY_REUSED")
                return Workspace.model_validate_json(old[1])
            w = transition(self.read(sid, db), command)
            result = w.model_dump_json()
            db.execute(
                "INSERT INTO event VALUES (?,?,?,?,?,?)",
                (
                    sid,
                    command.key,
                    w.version,
                    body,
                    datetime.now(UTC).isoformat(),
                    result,
                ),
            )
            db.execute("UPDATE workspace SET body=? WHERE id=?", (result, sid))
            db.commit()
            return w


def create_app(path=".local/commerce-v1.sqlite"):
    from pathlib import Path

    Path(path).parent.mkdir(parents=True, exist_ok=True)
    store = Store(path)
    app = FastAPI(title="Second Look synthetic workspace", version="1.0")
    app.add_middleware(
        TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost", "testserver"]
    )

    @app.post("/v1/sessions")
    def start():
        return {"session": store.create(), "version": 0, "ai": "offline"}

    @app.get("/v1/shop", response_model=Shop)
    def shop(x_session: str = Header()):
        return store.read(x_session).shop

    @app.get("/v1/chats")
    def search(q: str = "", x_session: str = Header()):
        w = store.read(x_session)
        return {
            "version": w.version,
            "chats": [
                {
                    "id": i,
                    "customer": c.customer,
                    "last": c.messages[-1] if c.messages else None,
                }
                for i, c in w.chats.items()
                if any(
                    fold(q) in fold(t)
                    for t in [c.customer.name, *[m.text for m in c.messages]]
                )
            ],
        }

    @app.get("/v1/chats/{chat}", response_model=Detail)
    def get(chat: str, x_session: str = Header()):
        w = store.read(x_session)
        if chat not in w.chats:
            raise HTTPException(404, "Unknown conversation")
        return view(w, w.chats[chat])

    @app.post("/v1/proposals", response_model=Preview)
    def preview(proposal: Proposal, x_session: str = Header()):
        try:
            return validate(store.read(x_session), proposal)
        except (Blocked, ValidationError) as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.get("/v1/chats/{chat}/trials/{index}", response_model=Review)
    def trial(chat: str, index: int, x_session: str = Header()):
        # read() owns an isolated snapshot. Exclude this chat's own holds.
        w = store.read(x_session)
        c = w.chats.get(chat)
        if not c or not 0 <= index < len(c.simulations):
            raise HTTPException(404, "Unknown trial")
        c.revisions.append(
            Revision(
                number=w.version, source="merchant", order=c.simulations[index].order
            )
        )
        result = review(w, c)
        result.blockers.append("Simulation only")
        result.next_step = "compare"
        return result

    @app.post("/v1/commands", response_model=Detail)
    def run(cmd: Command, x_session: str = Header()):
        try:
            w = store.run(x_session, cmd)
            return view(w, w.chats[cmd.chat])
        except (Blocked, ValidationError) as exc:
            raise HTTPException(409, str(exc)) from exc

    return app
