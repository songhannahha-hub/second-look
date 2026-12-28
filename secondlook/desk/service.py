"""Every merchant action, in one place. HTTP routes and the evaluation adapter both call this."""

import json
import os
import re
from contextlib import closing
from datetime import UTC, datetime

from hashlib import sha256
from pathlib import Path

from pydantic import Field

from ..commerce.api import Store, fold
from ..commerce.changes import Blocked, require
from ..commerce.commands import Command
from ..commerce.engine import accepted, material
from ..commerce.models import Change, Condition, Model, Reading, Text
from ..commerce.proposals import Proposal, Unsupported, validate
from ..commerce.consent import leftover
from ..commerce.scope import together
from ..commerce.wording import Voice, vnd
from ..intelligence import phrases
from ..intelligence.api import Job, Service
from ..intelligence.assistant import Route
from ..intelligence.assistant import trial as run_trial
from ..intelligence.provider import UNAVAILABLE, Failure, Gateway, configured, digest
from . import sample
from .prepared import Prepared, template
from .view import (
    bi,
    both,
    changes,
    diffs,
    inbox_row,
    label,
    options,
    order_view,
    terms_of,
    topic,
)

FALLBACK = {
    *UNAVAILABLE,
    "refused",
    "no_model_for_role",
    "budget_exhausted",
    "invalid_output",
    "invalid_provider_response",
    "output_limit",
    "invalid_usage",
    "unsupported_claim",
    "context_limit",
}
STYLES = {"default": "generate", "short": "shorten", "friendly": "friendlier", "formal": "professional"}

# Words that usually carry a condition, deadline or cancellation. They never change an order.
# They only stop a person from waving such a message through by accident.
CUES = {
    "condition": r"\b(neu|chi khi|chi lay|mien la|voi dieu kien|khong thi|if|only if|only when|unless|provided|as long as|otherwise)\b",
    "fee": r"\b(free ?ship\w*|mien phi|khong (them|ton|mat) (phi|ship)|no extra|free (delivery|shipping))\b",
    "deadline": r"\b(truoc (thu|ngay|chu nhat|tet|\d)|kip|cham nhat|before|by (mon|tue|wed|thu|fri|sat|sun|tomorrow|the)|deadline)",
    "cancel": r"\b(huy|cancel\w*|khong lay nua|bo don)\b",
    "single": r"\b(giao (mot|1) (lan|chuyen)|(single|one) (delivery|shipment)|partial)\b",
}
CUE_TEXT = {
    "condition": both("a condition", "một điều kiện"),
    "fee": both("a demand about fees", "yêu cầu về phí"),
    "deadline": both("a delivery deadline", "hạn giao hàng"),
    "cancel": both("a cancellation", "chuyện hủy đơn"),
    "single": both("a limit on the number of deliveries", "yêu cầu số lần giao"),
}


def cues(text):
    folded = fold(text)
    return [k for k, p in CUES.items() if re.search(p, folded)]


class Cue(Blocked):
    def __init__(self, found):
        super().__init__("Record what this message requires, or confirm that it requires nothing")
        self.found = found


class Added(Blocked):
    """The customer said yes and something more."""

    def __init__(self, words):
        super().__init__("Check the extra words before recording a yes")
        self.words = words


class DraftConflict(Blocked):
    pass


class LineEdit(Model):
    id: Text | None = None
    product: Text | None = None
    color: Text | None = None
    size: Text | None = None
    quantity: int = Field(strict=True, ge=0, le=100000)


class ManualReading(Model):
    """What the merchant says a message means, recorded against the customer's own words."""

    lines: list[LineEdit] | None = None
    questions: list[Text] = []
    conditions: list[Condition] = []
    released: list[Text] = []
    area: Text | None = None
    split: bool = False
    cancel: bool = False
    withdraws: bool = False
    acknowledge: bool = False


class Desk:
    def __init__(self, path=".local/desk.sqlite", provider="auto", session_limit=None, daily_limit=None, account=None):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.store = Store(path)
        if provider == "auto":
            provider = configured()
            if provider is None and os.getenv("SL_AI_LIVE") != "1":
                provider = Prepared()
        env = lambda name, d: int(os.getenv(name, str(d)))  # noqa: E731
        self.gateway = Gateway(
            self.store,
            provider,
            env("SL_AI_SESSION_MICRO", 1000000) if session_limit is None else session_limit,
            env("SL_AI_DAILY_MICRO", 3000000) if daily_limit is None else daily_limit,
            account,
        )
        self.ai = Service(self.gateway)
        self.ai.private_history = self.private_history
        self.ai.context = lambda sid, chat, w: (self.voice(sid, chat), self.heard(sid, chat, w))
        with closing(self.store.connect()) as db:
            db.executescript("""
    CREATE TABLE IF NOT EXISTS desk_chat(s TEXT, chat TEXT, meta TEXT, seen INTEGER DEFAULT 0, position INTEGER,
      draft TEXT DEFAULT '', draft_rev INTEGER DEFAULT 0, draft_after INTEGER, PRIMARY KEY(s,chat));
    CREATE TABLE IF NOT EXISTS desk_text(s TEXT, chat TEXT, message INTEGER, tr TEXT, spans TEXT, via TEXT,
      PRIMARY KEY(s,chat,message));
    CREATE TABLE IF NOT EXISTS desk_held(s TEXT, chat TEXT, message INTEGER, print TEXT, body TEXT, PRIMARY KEY(s,chat));
    CREATE TABLE IF NOT EXISTS desk_heard(s TEXT, chat TEXT, message INTEGER, body TEXT, PRIMARY KEY(s,chat));
    CREATE TABLE IF NOT EXISTS desk_reply(s TEXT, chat TEXT, print TEXT, style TEXT, body TEXT, PRIMARY KEY(s,chat));
    CREATE TABLE IF NOT EXISTS desk_private(s TEXT, chat TEXT, n INTEGER, key TEXT, q TEXT, body TEXT, version INTEGER,
      PRIMARY KEY(s,chat,n), UNIQUE(s,key));
    CREATE TABLE IF NOT EXISTS desk_note(s TEXT, chat TEXT, version INTEGER, kind TEXT, body TEXT);
   """)

    # ---- storage helpers. Sessions are stored hashed outside the workspace table.
    def q(self, sql, *args):
        with closing(self.store.connect()) as db:
            return db.execute(sql, args).fetchall()

    def meta(self, sid, chat):
        row = self.q("SELECT meta FROM desk_chat WHERE s=? AND chat=?", digest(sid), chat)
        return json.loads(row[0][0]) if row else {}

    def voice(self, sid, chat):
        return Voice(**self.meta(sid, chat).get("voice", {}))

    def note(self, sid, chat, version, kind, body=None):
        self.q("INSERT INTO desk_note VALUES (?,?,?,?,?)", digest(sid), chat, version, kind, json.dumps(body, ensure_ascii=False))

    def save_text(self, sid, chat, message, tr=None, spans=None, via=None):
        self.q(
            """INSERT INTO desk_text VALUES (?,?,?,?,?,?) ON CONFLICT(s,chat,message) DO UPDATE SET
      tr=coalesce(excluded.tr,tr), spans=coalesce(excluded.spans,spans), via=coalesce(excluded.via,via)""",
            digest(sid), chat, message, tr, json.dumps(spans) if spans else None, via,
        )

    def register(self, sid, chat, meta, seen=0):
        s = digest(sid)
        self.q(
            "INSERT INTO desk_chat(s,chat,meta,seen,position) VALUES (?,?,?,?,(SELECT count(*) FROM desk_chat WHERE s=?))",
            s, chat, json.dumps(meta, ensure_ascii=False), seen, s,
        )

    def start(self, workspace=None):
        """A new isolated session. Without a workspace it opens the fictional shop."""
        if workspace is not None:
            return self.store.create(workspace)
        w = sample.workspace(datetime.now(UTC))
        _, texts, spans = sample.built()
        sid = self.store.create(w)
        for p in sample.people():
            k, n = p["id"], len(p["messages"])
            fresh = p["messages"][-1]["from"] == "customer" and k in ("linh", "emma")
            keep = {x: p[x] for x in ("note", "voice", "past", "script", "extras", "pinned") if x in p}
            self.register(sid, k, {**keep, "origin": "sample"}, n - 1 if fresh else n)
        for (k, i), tr in texts.items():
            self.save_text(sid, k, i, tr, spans.get((k, i)))
        return sid

    def run(self, sid, chat, action, expected, key):
        return self.store.run(sid, Command(key=key, expected=expected, chat=chat, action=action))

    # ---- fingerprints. A suggestion is shown only while everything it was based on is unchanged.
    @staticmethod
    def chat_print(c, upto=None):
        if upto is not None:
            # A reading depends on what came before its message, not on replies sent since.
            c = c.model_copy(update={"messages": c.messages[: upto + 1]})
        body = c.model_dump_json(exclude={"draft", "suggestions", "private", "simulations"})
        return sha256(body.encode()).hexdigest()

    def reply_print(self, w, chat):
        c = w.chats[chat]
        holds = [
            [k, o.confirmed.offer.plan.holds] for k, o in w.chats.items() if o is not c and o.confirmed
        ]
        body = self.chat_print(c) + w.shop.model_dump_json(exclude={"records", "version"}) + json.dumps(holds)
        return sha256((body + str(len(c.simulations))).encode()).hexdigest()

    def held(self, sid, chat, c):
        rows = self.q("SELECT message,print,body FROM desk_held WHERE s=? AND chat=?", digest(sid), chat)
        if rows and c.pending and rows[0][0] == c.pending[0] and rows[0][1] == self.chat_print(c, c.pending[0]):
            return json.loads(rows[0][2])
        return None

    def heard(self, sid, chat, w):
        """Tone and language of the newest customer message, if nothing was said since."""
        c = w.chats[chat]
        held = self.held(sid, chat, c)
        if held:
            return held["analysis"]
        rows = self.q("SELECT message,body FROM desk_heard WHERE s=? AND chat=?", digest(sid), chat)
        if rows and rows[0][0] == len(c.messages) - 1 and not c.pending:
            a = json.loads(rows[0][1])
            # Applied questions already live in the engine, which knows when they are answered.
            a["reading"]["questions"] = []
            return a
        return None

    # ---- incoming messages
    def open(self, sid, chat, name, voice, expected, key, origin="new", meta=None):
        w = self.run(sid, chat, {"kind": "open", "customer": {"id": chat, "name": name}}, expected, key)
        if not self.q("SELECT 1 FROM desk_chat WHERE s=? AND chat=?", digest(sid), chat):
            self.register(sid, chat, {"voice": voice, "origin": origin, "script": [], "extras": [], **(meta or {})})
        return w

    def receive(self, sid, chat, text, expected, key):
        """A customer message. A direct answer to a sent offer is linked to it, never accepted by it."""
        w = self.store.read(sid)
        c = w.chats.get(chat)
        require(c is not None, "Unknown conversation")
        if c.pending:
            # They wrote again before an unclear message was settled. Keep it visible and blocking,
            # and let the new message explain it.
            # The merchant has usually answered meanwhile, so the stored reading is matched by
            # message and not by the state it was read against.
            i = c.pending[0]
            rows = self.q("SELECT body FROM desk_held WHERE s=? AND chat=? AND message=?", digest(sid), chat, i)
            if rows and self.held_view(w, c, json.loads(rows[0][0]), False)["kind"] == "unclear":
                aside = {"intent": "report", "unresolved": True, "evidence": {"message": i, "quote": c.messages[i].text}}
                w = self.run(sid, chat, {"kind": "interpret", "reading": aside}, expected, key + ":aside")
                expected, c = w.version, w.chats[chat]
        link = None
        if c.current is not None and not accepted(c) and c.offers[c.current].sent == len(c.messages) - 1:
            link = c.current
        return self.run(sid, chat, {"kind": "customer", "text": text, "reply_to_offer": link}, expected, key)

    def read(self, sid, chat, expected, key):
        """Read the oldest pending message. Apply it only when every check passes."""
        out = self.ai.run(sid, Job(key=key, expected=expected, chat=chat, action="reread"))
        got = out["interpretation"]
        a = got["analysis"]
        i = a["reading"]["evidence"]["message"]
        here = [[x["start"], x["end"]] for x in got["spans"] if x["message"] == i]
        self.save_text(sid, chat, i, a.get("translation") or None, here)
        s = digest(sid)
        self.q("INSERT OR REPLACE INTO desk_heard VALUES (?,?,?,?)", s, chat, i, json.dumps(a, ensure_ascii=False))
        meta = self.meta(sid, chat)
        if meta.get("voice", {}).get("language") not in (None, a["language"]):
            meta["voice"]["language"] = a["language"]  # answer in the language they just used
            self.q("UPDATE desk_chat SET meta=? WHERE s=? AND chat=?", json.dumps(meta, ensure_ascii=False), s, chat)
        w = self.store.read(sid)
        if got["valid"]:
            require(w.version == expected, "STALE: reload workspace")
            self.apply(sid, chat, w, got["proposal"], key + ":apply")
            return {"applied": True}
        self.q(
            "INSERT OR REPLACE INTO desk_held VALUES (?,?,?,?,?)",
            s, chat, i, self.chat_print(w.chats[chat], i), json.dumps(got, ensure_ascii=False),
        )
        return {"applied": False}

    def apply(self, sid, chat, w, proposal, key, checked=False):
        p = Proposal.model_validate({**proposal, "expected": w.version})
        try:
            validate(w, p)
        except Unsupported:
            # Only a person may vouch for a number the customer didn't type. The engine still
            # checks that the change is possible.
            require(checked, "Check these numbers against the message")
        return self.run(sid, chat, {"kind": "interpret", "reading": p.reading.model_dump(mode="json")}, w.version, key)

    @staticmethod
    def pure(held):
        """An answer to an offer that adds nothing else. Anything added needs new terms."""
        a = held["analysis"]
        r = a["reading"]
        return not any(
            r.get(k) for k in ("operations", "conditions", "permission", "area", "support", "released", "withdraws")
        ) and not a["clarification"].strip() and set(held["holds"]) <= {"authority", "masked"}

    def decide(self, sid, chat, decision, expected, key, acknowledge=False):
        """The merchant checks a held message. Only the customer's words can carry consent."""
        w = self.store.read(sid)
        require(w.version == expected, "STALE: reload workspace")
        c = w.chats[chat]
        require(c.pending, "Nothing is waiting to be read")
        i = c.pending[0]
        m = c.messages[i]
        held = self.held(sid, chat, c)
        quote = {"message": i, "quote": m.text}
        if decision in ("accept", "refuse"):
            require(m.reply_to_offer is not None and m.reply_to_offer == c.current, "This message does not answer a current offer")
            if held:
                require(self.pure(held), "They added something new. Apply the change, then send updated terms")
                require(held["analysis"]["offer_response"] == decision,
                        "The reading does not support this decision. Ask for a fresh, explicit answer.")
                questions = held["analysis"]["reading"]["questions"]
            else:
                questions = []
            found = []
            if decision == "accept":
                found, conditional = leftover(m.text, c.offers[c.current], w.shop, questions)
                if conditional and not acknowledge and cues(m.text):
                    raise Cue(cues(m.text))
                require(not conditional, "Their yes depends on something. Record the condition, then send updated terms")
                if found and not acknowledge:
                    raise Added(found)
            w = self.run(sid, chat, {
                "kind": "response", "attested": True, "questions": questions,
                "response": {"offer": c.current, "decision": decision, "evidence": quote},
            }, expected, key)
            # An override is kept in the history with the words the merchant was shown.
            self.note(sid, chat, w.version, decision, {"message": i, "words": found})
            return w
        require(decision == "apply" and held and held["attestable"], "This message needs your own reading")
        proposal = json.loads(json.dumps(held["proposal"]))
        proposal["reading"]["unread"] = []
        if held["analysis"]["offer_response"] == "revoke":
            proposal["reading"]["withdraws"] = True
        w = self.apply(sid, chat, w, proposal, key, checked=held["holds"] == ["derived"])
        self.note(sid, chat, w.version, "checked", {"message": i})
        return w

    def manual(self, sid, chat, body: ManualReading, expected, key):
        w = self.store.read(sid)
        require(w.version == expected, "STALE: reload workspace")
        c = w.chats[chat]
        require(c.pending, "Nothing is waiting to be read")
        i = c.pending[0]
        text = c.messages[i].text
        recorded = {
            "condition": bool(body.conditions or body.split or body.released),
            "fee": any(t.kind in ("free_shipping", "no_extra_fee", "other") for t in body.conditions) or "free_shipping" in body.released or "no_extra_fee" in body.released,
            "deadline": any(t.day or t.kind == "other" for t in body.conditions),
            "cancel": body.cancel,
            "single": any(t.kind == "single" for t in body.conditions) or (body.split and not together(text)[2]),
        }
        found = [k for k in cues(text) if not recorded[k]]
        if body.split and "single" not in found and together(text)[2] and not recorded["single"]:
            found.append("single")  # permission was recorded, but part of the message limits it
        if found and not body.acknowledge:
            raise Cue(found)
        ops = self.edits(w, c, body.lines, f"m{i}-") if body.lines is not None else []
        reading = Reading(
            evidence={"message": i, "quote": text},
            intent="cancel_request" if body.cancel else "request" if ops or body.area or body.conditions or body.split or body.released else "question" if body.questions else "report",
            operations=ops,
            questions=body.questions,
            conditions=body.conditions,
            released=body.released,
            withdraws=body.withdraws,
            area=body.area,
            permission={"split": True} if body.split else None,
        )
        w = self.run(sid, chat, {"kind": "interpret", "reading": reading.model_dump(mode="json")}, expected, key)
        self.note(sid, chat, w.version, "read_by_you", {"message": i, "cues": found, "changed": material(reading)})
        return w

    @staticmethod
    def edits(w, c, wanted, prefix):
        """Difference between the lines on screen and the current order, as engine operations."""
        rows = {x.id: x for x in c.order.lines}
        ops = []
        kept = set()
        for n, x in enumerate(wanted):
            unit = w.shop.products[x.product].unit if x.product in w.shop.products else None
            attrs = {"product": x.product, "color": x.color, "size": x.size, "unit": unit}
            old = rows.get(x.id) if x.id else None
            if old is None:
                require(x.id is None, "That line is no longer in the order")
                if x.quantity:
                    ops.append({"kind": "add", "ids": [f"{prefix}{n}"], "quantity": x.quantity, "attributes": attrs})
                continue
            kept.add(old.id)
            if not x.quantity:
                ops.append({"kind": "remove", "ids": [old.id]})
                continue
            if old.unit and unit and old.unit != unit:
                # A different counting unit is a different item, never a conversion.
                ops += [{"kind": "remove", "ids": [old.id]}, {"kind": "add", "ids": [f"{prefix}{n}"], "quantity": x.quantity, "attributes": attrs}]
                continue
            changed = {k: v for k, v in attrs.items() if v is not None and v != getattr(old, k)}
            if changed:
                ops.append({"kind": "attributes", "ids": [old.id], "attributes": changed})
            if x.quantity != old.quantity:
                ops.append({"kind": "set", "ids": [old.id], "quantity": x.quantity})
        ops += [{"kind": "remove", "ids": [i]} for i in rows if i not in kept]
        return ops

    def correct(self, sid, chat, line: LineEdit, expected, key):
        w = self.store.read(sid)
        require(w.version == expected, "STALE: reload workspace")
        c = w.chats[chat]
        others = [
            LineEdit(id=x.id, product=x.product, color=x.color, size=x.size, quantity=x.quantity)
            for x in c.order.lines
            if x.id != line.id
        ]
        ops = self.edits(w, c, [line, *others], f"e{w.version}-")
        require(ops, "Nothing changed")
        return self.run(sid, chat, {"kind": "correct", "correction": {"reason": "Merchant correction", "operations": ops}}, expected, key)

    # ---- outgoing
    def suggestion(self, sid, w, chat, opts, step):
        """The exact offer when one is due, otherwise the newest reply that still fits the facts."""
        c = w.chats[chat]
        spoke = bool(c.messages) and c.messages[-1].author == "customer"
        covered = {"shipping_fee", "total", "price", "unit_price", "delivery_date"}
        pick = next((o for o in opts if not o["refused"]), None)
        full = pick and pick["scope"] == "full"
        other = [
            q.topic for q in c.questions
            if q.answered_by is None and q.topic not in (covered if full else {"delivery_date"})
        ]
        body = {"waiting": not spoke, "first": [topic(t) for t in dict.fromkeys(other)]}
        held = self.held(sid, chat, c) if c.pending else None
        unclear = bool(held) and self.held_view(w, c, held, False)["kind"] == "unclear"
        # A later message replaces an open offer, so anything else is answered before it.
        if step in ("offer", "recap") and pick and not (spoke and other):
            return {**body, "kind": "offer", "waiting": False, "option": pick["key"], "scope": pick["scope"], "text": pick["text"], "source": "engine"}
        rows = self.q("SELECT print,style,body FROM desk_reply WHERE s=? AND chat=?", digest(sid), chat)
        if rows and rows[0][0] == self.reply_print(w, chat):
            return {**body, "kind": "reply", "style": rows[0][1], **json.loads(rows[0][2])}
        # Answer an unread message only to ask what it means. Otherwise read it first.
        due = spoke and step != "confirm" and (not c.pending or unclear)
        return {**body, "kind": "none", "needed": due}

    def compose(self, sid, chat, style, expected, key):
        """Write a reply from checked facts. If the provider fails, use the plain wording and say so."""
        w = self.store.read(sid)
        require(w.version == expected, "STALE: reload workspace")
        c = w.chats[chat]
        source, reason = "ai", None
        try:
            job = Job(key=key, expected=expected, chat=chat, action=STYLES[style])
            r = self.write(sid, job)
            if self.gateway.mode == "recorded_example" or self.gateway.provider and self.gateway.route("writer")[0] == "none":
                source = "template"
        except Failure as exc:
            if str(exc) not in FALLBACK:
                raise
            reason, source = str(exc), "template"
            r = phrases.compose(template, w, c, self.heard(sid, chat, w), STYLES[style], None, self.voice(sid, chat))
        body = {
            "text": {"vi": r["vi"], "en": r["en"]},
            "covers": r["covers"],
            "asks": r["asks"],
            "facts": [{"label": bi(a), "value": bi(b), "source": bi(d)} for a, b, d in r["facts"]],
            "unchecked": [topic(t) for t in r["private_checks"]],
            "source": source,
            "reason": reason,
        }
        self.q("INSERT OR REPLACE INTO desk_reply VALUES (?,?,?,?,?)", digest(sid), chat, self.reply_print(w, chat), style, json.dumps(body, ensure_ascii=False))
        return body

    def write(self, sid, job):
        """Composition alone. Reading a message is a separate, visible step."""
        g, s = self.gateway, digest(sid)
        w = self.store.read(sid)
        cached = g.start(s, job.key, digest(job.model_dump_json()), w.version)
        if cached:
            return cached["reply"]

        # With no model for the writer, the plain sentences are the choice and not a failure.
        plain = g.provider is not None and g.route("writer")[0] == "none"

        def call(*args):
            return template(*args) if plain else g.call(sid, job.key, *args)

        try:
            r = phrases.compose(call, w, w.chats[job.chat], self.heard(sid, job.chat, w), job.action, None, self.voice(sid, job.chat))
            result = {"key": job.key, "version": w.version, "chat": job.chat, "mode": g.mode, "reply": r}
            g.finish(sid, job.key, "ok", json.loads(json.dumps(result, ensure_ascii=False)))
            return r
        except Failure as exc:
            if str(exc) not in ("cancelled", "stale") or self.ai.running(s, job.key):
                g.finish(sid, job.key, str(exc))
            raise

    def send(self, sid, chat, text, expected, key, elsewhere=False):
        """Record a message to the customer. Free text never becomes an offer."""
        w = self.store.read(sid)
        require(w.version == expected, "STALE: reload workspace")
        c = w.chats[chat]
        rows = self.q("SELECT print,body FROM desk_reply WHERE s=? AND chat=?", digest(sid), chat)
        answers, tr = [], None
        if rows and rows[0][0] == self.reply_print(w, chat):
            body = json.loads(rows[0][1])
            if text.strip() in (body["text"]["vi"], body["text"]["en"]):
                tr = body["text"]["en" if text.strip() == body["text"]["vi"] else "vi"]
                answers = [i for i, q in enumerate(c.questions) if q.answered_by is None and q.topic in body["covers"]]
        w = self.run(sid, chat, {"kind": "sent", "text": text, "answers": answers}, expected, key)
        n = len(w.chats[chat].messages) - 1
        self.save_text(sid, chat, n, tr, via="elsewhere" if elsewhere else None)
        self.clear_draft(sid, chat, text)
        self.mark_seen(sid, chat, n + 1)
        return w

    def likely_answered(self, w, chat):
        """Open questions the newest merchant message seems to answer. A person still decides."""
        c = w.chats[chat]
        if not c.messages or c.messages[-1].author != "merchant":
            return []
        t = fold(c.messages[-1].text)
        amount = re.search(r"\d[\d.,]*\s*(k|d|đ|vnd|nghin|ngan|tr|trieu)\b|\d{1,3}([.,]\d{3})+", t)
        when = re.search(r"\b(thu (hai|ba|tu|nam|sau|bay)|chu nhat|t[2-7]|cn|hom nay|ngay mai|mai|(mon|tues|wednes|thurs|fri|satur|sun)day|today|tomorrow)\b|\d{1,2}/\d{1,2}", t)
        says = {
            "shipping_fee": amount and re.search(r"\b(ship\w*|phi giao|van chuyen|delivery fee)\b", t) or re.search(r"\b(free ?ship|mien phi (ship|giao|van chuyen))", t),
            "total": amount and re.search(r"\b(tong|total|het)\b", t),
            "price": amount and re.search(r"\b(gia|moi (cai|bo|ao)|si|le|each|per|price)\b|/\s*(cai|bo|ao|quan)", t),
            "unit_price": amount and re.search(r"\b(gia|moi (cai|bo|ao)|si|le|each|per|price)\b|/\s*(cai|bo|ao|quan)", t),
            "delivery_date": when and re.search(r"\b(giao|nhan|toi|den|deliver\w*|arriv\w*)\b", t),
            "stock": re.search(r"\b(con (hang|size|mau|\d+)|het (hang|size|mau)|co san|du hang|in stock|out of stock|sold out|we have)\b", t),
        }
        promise = re.search(r"\b(kiem tra|de em (hoi|xem)|hoi lai|bao (lai|sau)|let me check|i'll check|get back)\b", t)
        return [] if promise else [i for i, q in enumerate(c.questions) if q.answered_by is None and says.get(q.topic)]

    def settle(self, sid, chat, message, expected, key, acknowledge=False):
        """The merchant says an unclear message needs nothing more."""
        w = self.store.read(sid)
        require(message < len(w.chats[chat].messages), "Unknown message")
        found = cues(w.chats[chat].messages[message].text)
        if found and not acknowledge:
            raise Cue(found)
        w = self.run(sid, chat, {"kind": "settle", "message": message}, expected, key)
        self.note(sid, chat, w.version, "settled", {"message": message, "cues": found})
        return w

    def offer(self, sid, chat, option, expected, key):
        """Send exact terms. The browser names a plan, the server writes and records it."""
        w = self.store.read(sid)
        require(w.version == expected, "STALE: reload workspace")
        c = w.chats[chat]
        from ..commerce.engine import view as engine_view

        voice = self.voice(sid, chat)
        opts = options(w, c, engine_view(w, c)["review"], voice)
        pick = next((o for o in opts if o["key"] == option), None)
        require(pick is not None, "These terms changed. Check the new ones before sending")
        said, other = (pick["text"]["vi"], pick["text"]["en"]) if voice.language == "vi" else (pick["text"]["en"], pick["text"]["vi"])
        w = self.run(sid, chat, {"kind": "offer", "option": pick["index"], "scope": pick["scope"], "wording": said}, expected, key)
        self.save_text(sid, chat, len(w.chats[chat].messages) - 1, other)
        self.mark_seen(sid, chat, len(w.chats[chat].messages))
        return w

    # ---- drafts have their own revision, so typing never invalidates a reading in progress
    def draft(self, sid, chat, text, revision):
        s = digest(sid)
        w = self.store.read(sid)
        require(chat in w.chats, "Unknown conversation")
        with closing(self.store.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT draft,draft_rev,draft_after FROM desk_chat WHERE s=? AND chat=?", (s, chat)).fetchone()
            if row[0] == text:
                return {"text": text, "revision": row[1]}
            if row[1] != revision:
                db.rollback()
                raise DraftConflict("This draft was changed in another window")
            after = row[2] if row[0] and text else len(w.chats[chat].messages) if text else None
            db.execute("UPDATE desk_chat SET draft=?, draft_rev=draft_rev+1, draft_after=? WHERE s=? AND chat=?", (text[:2000], after, s, chat))
            db.commit()
            return {"text": text[:2000], "revision": row[1] + 1}

    def clear_draft(self, sid, chat, sent):
        """Sending clears only the text that was sent. Anything else typed stays."""
        self.q("UPDATE desk_chat SET draft='', draft_rev=draft_rev+1, draft_after=NULL WHERE s=? AND chat=? AND trim(draft)=?", digest(sid), chat, sent.strip())

    def mark_seen(self, sid, chat, n):
        self.q("UPDATE desk_chat SET seen=max(seen,?) WHERE s=? AND chat=?", n, digest(sid), chat)

    # ---- private help. Nothing here can write to the order or to the customer.
    def private_history(self, sid, chat):
        """Only completed turns from this desk conversation, in display order."""
        rows = self.q(
            "SELECT q,body,version FROM desk_private WHERE s=? AND chat=? ORDER BY n DESC LIMIT 16",
            digest(sid), chat,
        )
        history = []
        for q, body, version in reversed(rows):
            card = json.loads(body)
            history.append({
                "version": version, "question": json.loads(q)["vi"],
                "answer": {"text": card["text"]["vi"]},
                "route": card.get("route", {"tools":[]}),
            })
        return history

    def private(self, sid, chat, question, key, body, version):
        s = digest(sid)
        self.q(
            "INSERT OR IGNORE INTO desk_private VALUES (?,?,(SELECT count(*) FROM desk_private WHERE s=? AND chat=?),?,?,?,?)",
            s, chat, s, chat, key, json.dumps(question, ensure_ascii=False), json.dumps(body, ensure_ascii=False), version,
        )
        return body

    def trial(self, sid, chat, change: Change, key, question=None, expected=None):
        w = self.store.read(sid)
        c = w.chats[chat]
        require(c.order.lines, "There is no order to try this on")
        if expected is not None:
            require(w.version == expected, "STALE: reload workspace")
        route = Route(tools=["trial"], trial=change)
        t = run_trial(w, c, route)
        card = self.trial_card(sid, chat, w, c, t)
        card["route"] = route.model_dump(mode="json")
        return self.private(sid, chat, question or both("What if this changes?", "Nếu đổi thế này thì sao?"), key, card, w.version)

    def try_transfer(self, sid, chat, line, quantity, color, size, expected, key):
        """'Move 2 from white to black', asked as a question. Uses the real reducer and prices."""
        from ..commerce.wording import color as named

        w = self.store.read(sid)
        c = w.chats[chat]
        src = next((x for x in c.order.lines if x.id == line), None)
        require(src is not None, "That line is no longer in the order")
        want = (src.product, color or src.color, size or src.size)
        require(want != (src.product, src.color, src.size), "Choose a different colour or size")
        to = next((x for x in c.order.lines if (x.product, x.color, x.size) == want), None)
        op = {"kind": "move", "ids": [line], "quantity": quantity, "target": to.id if to else "try"}
        if not to:
            op["attributes"] = {k: v for k, v in (("color", color), ("size", size)) if v}
        a, b = named(src.color), named(want[1])
        end = f" size {want[2]}" if size and size != src.size else ""
        q = both(f"What if {quantity} {a[1]} become {b[1]}{end}?", f"Nếu đổi {quantity} {a[0]} thành {b[0]}{end}?")
        return self.trial(sid, chat, Change(operations=[op]), key, q, expected)

    def courier(self, sid, chat, area, days, source, expected, key):
        """Record one area's verified days. Other areas keep theirs."""
        w = self.store.read(sid)
        keep = [x.model_dump(mode="json") for x in w.shop.slots if x.area != area]
        new = [{"area": area, "pickup": str(d), "arrival": str(d), "source": source} for d in sorted(set(days))]
        return self.run(sid, chat, {"kind": "courier", "slots": keep + new}, expected, key)

    def trial_card(self, sid, chat, w, c, t):
        after = t["proposed"]
        voice = self.voice(sid, chat)
        plans = t["plans"]
        fit = sorted(plans, key=lambda p: (len(p["unmet_conditions"]), len(p["drops"]), p["drops"][-1].day))
        from ..commerce.wording import day, joined, lines

        unresolved = not after.lines or any(reason.startswith("Resolve product") for reason in t["blockers"])
        if unresolved:
            delivery = both("Check the product, colour and size before quoting stock or dates.",
                            "Kiểm tra sản phẩm, màu và size trước khi báo hàng hay ngày giao.")
        elif fit:
            p = fit[0]
            vi, en = joined([(f"{sum(d.items.values())} {day(d.day)[0]}", f"{sum(d.items.values())} on {day(d.day)[1]}") for d in p["drops"]])
            delivery = both(en + ("" if not p["unmet_conditions"] else ", still misses a condition"), vi + ("" if not p["unmet_conditions"] else ", vẫn chưa đạt điều kiện"))
        elif t["shortages"]:
            delivery = both("Short: " + ", ".join(f"{n} × {k}" for k, n in t["shortages"].items()), "Thiếu: " + ", ".join(f"{n} × {k}" for k, n in t["shortages"].items()))
        else:
            delivery = both("All on the shelf, courier not checked", "Có sẵn hàng, chưa hỏi bên giao hàng")
        vi, en = lines(w.shop, after)
        you, me = voice.customer, voice.shop
        a, b = t["goods_before"], t["goods_after"]
        same = both("Goods stay the same price.", "Tiền hàng không đổi.")
        move = both(f"Goods change by {vnd(abs(b - a))[1]} {'more' if b > a else 'less'}.", f"Tiền hàng {'tăng' if b > a else 'giảm'} {vnd(abs(b - a))[0]}.") if a is not None and b is not None and a != b else same if a is not None and a == b else both("Some prices aren’t known yet.", "Chưa đủ thông tin để tính giá.")
        ok = not t["shortages"]
        now = bool(t["actual_shortages"])
        lead = both("That would clear the shortage.", "Như vậy sẽ đủ hàng.") if ok and now else both("Everything would still be on the shelf.", "Hàng vẫn có sẵn đủ.") if ok else both("It would still be short.", "Như vậy vẫn thiếu hàng.")
        if unresolved:
            lead = both("This combination hasn’t been verified.", "Chưa xác minh được mẫu này.")
        ask = both(f"Would you like to change the order to {en}?", f"{voice.yes}{you} đổi đơn thành {vi} được không{voice.soft}?")
        if unresolved:
            # Missing sizes can be clarified without promising a particular SKU.
            known = all(
                x.product in w.shop.products and x.unit == w.shop.products[x.product].unit
                and any(v.variant.product == x.product and v.variant.color == x.color
                        and x.size in (None, v.variant.size) for v in w.shop.stock.values())
                for x in after.lines
            )
            ask = both("Before changing the order, which sizes would you like?",
                       "Dạ trước khi đổi đơn, mình chọn size nào cho từng màu ạ?") if known and after.lines else None
        if voice.yes and ask:
            ask["vi"] = ask["vi"].replace(voice.yes, voice.yes.strip() + " ", 1)
        return {
            "text": both(f"{lead['en']} {move['en']}", f"{lead['vi']} {move['vi']}"),
            "basis": [],
            "unknown": both("The price list has no cost prices, so profit isn’t known.", "Bảng giá không có giá vốn nên chưa biết lãi.") if a != b else None,
            "trial": {
                "diffs": diffs(c.order, after),
                "goods_before": a,
                "goods_after": b,
                "delivery": delivery,
                "ask": ask if (unresolved or ok) and not c.po_conflict and not (c.po and c.po.lines is not None and c.po.lines != after.lines) else None,
            },
            "source": "engine",
        }

    def starters(self, w, c, order):
        """Questions the engine can answer without a model."""
        out = []
        if order["next"] in ("workshop", "alternative", "offer") and order["short"]:
            s = order["short"][0]
            v = w.shop.stock[s["sku"]].variant
            rows = [x for x in c.order.lines if (x.product, x.color, x.size) == (v.product, v.color, v.size)]
            spare = sorted(
                (k for k in w.shop.stock.values() if k.variant.product == v.product and k.variant.size == v.size and k.variant.color != v.color),
                key=lambda k: (-any(x.color == k.variant.color for x in c.order.lines), -k.available),
            )
            if rows and spare and rows[0].quantity >= s["short"]:
                to = spare[0].variant.color
                from ..commerce.wording import color

                vi, en = color(to)
                line = next((x for x in c.order.lines if (x.product, x.color, x.size) == (v.product, to, v.size)), None)
                op = {"kind": "move", "ids": [rows[0].id], "quantity": s["short"], "target": line.id if line else "try"}
                if not line:
                    op["attributes"] = {"color": to}
                out.append({"id": "swap", "label": both(f"What if the {s['short']} short ones switch to {en}?", f"Nếu {s['short']} bộ thiếu đổi sang {vi}?"), "change": {"operations": [op]}})
        if order["left"]:
            out.append({"id": "open", "label": both("What’s still open on this order?", "Đơn này còn thiếu gì?")})
        if c.order.lines:
            out.append({"id": "stock", "label": both("How much of this is on the shelf?", "Kho còn bao nhiêu?")})
        return out

    def ask(self, sid, chat, question, expected, key):
        w = self.store.read(sid)
        require(w.version == expected, "STALE: reload workspace")
        c = w.chats[chat]
        order = self.order(sid, w, chat)
        hit = next((s for s in self.starters(w, c, order) if question.strip() in (s["id"], s["label"]["en"], s["label"]["vi"])), None)
        if hit and hit["id"] == "swap":
            return self.trial(sid, chat, Change.model_validate(hit["change"]), key, hit["label"])
        if hit and hit["id"] == "open":
            left = [x for x in order["requirements"] if not x["ok"]]
            wording = {"agreed": both("their yes to the total", "khách đồng ý tổng tiền"), "delivery": both("delivery dates", "ngày giao"), "stock": both("stock", "đủ hàng"), "items": both("item details", "thông tin món"), "read": both("an unread message", "tin chưa đọc")}
            names = [
                both("an answer on " + x["label"]["en"], "trả lời về " + x["label"]["vi"]) if x["id"] == "question" else wording.get(x["id"], x["label"])
                for x in left
            ]
            return self.private(sid, chat, hit["label"], key, {
                "text": both(f"{len(left)} {'thing' if len(left) == 1 else 'things'} left: " + ", ".join(n["en"][0].lower() + n["en"][1:] for n in names) + ".", f"Còn {len(left)} mục: " + ", ".join(n["vi"][0].lower() + n["vi"][1:] for n in names) + "."),
                "basis": [{"label": x["label"], "value": x["detail"], "msg": x["msg"]} for x in left if x["detail"] or x["msg"] is not None],
                "unknown": None, "trial": None, "source": "engine",
            }, w.version)
        if hit and hit["id"] == "stock":
            from ..intelligence.assistant import tools

            free = tools(w, c, Route(tools=["availability"]))["availability"]
            rows = []
            for x in c.order.lines:
                sku = f"{x.product}-{x.color}-{x.size}"
                if sku in free:
                    rows.append({"label": label(x), "value": both(f"{free[sku]} free, order needs {x.quantity}", f"còn {free[sku]}, đơn cần {x.quantity}"), "msg": None})
            short = order["short"]
            return self.private(sid, chat, hit["label"], key, {
                "text": both("Enough on the shelf for everything with a known size and colour.", "Đủ hàng cho các món đã rõ màu và size.") if not short else both("Not enough for " + ", ".join(s["label"]["en"] for s in short) + ".", "Chưa đủ " + ", ".join(s["label"]["vi"] for s in short) + "."),
                "basis": rows, "trial": None, "source": "engine",
                "unknown": both("Items without a size or colour can’t be checked yet.", "Món chưa rõ màu hoặc size thì chưa kiểm tra được.") if order["missing"] else None,
            }, w.version)
        out = self.ai.run(sid, Job(key=key, expected=expected, chat=chat, action="ask", question=question))["private"]
        names = {"trial": both("What-if", "Hỏi thử"), "history": both("This conversation", "Đoạn chat"), "availability": both("Stock count", "Tồn kho"), "catalog": both("Price list", "Bảng giá"), "pricing": both("Price list", "Bảng giá"), "delivery": both("Courier dates", "Lịch giao"), "workshop": both("Workshop", "Xưởng"), "permissions": both("What the customer agreed", "Điều khách đồng ý"), "constraints": both("What’s still open", "Mục còn thiếu"), "changes": both("Order history", "Lịch sử đơn"), "interpretation": both("How it was read", "Cách đọc tin"), "inbox": both("Other conversations", "Hội thoại khác"), "sums": both("Worked out by the app", "App tự tính")}
        a = out["answer"]
        # Records hold plain integers. People read grouped ones.
        a["text"] = re.sub(r"(?<![\d.,/-])\d{5,12}(?![\d.,/-]\d|\d)", lambda m: f"{int(m[0]):,}".replace(",", "." if self.voice(sid, chat).language == "vi" else ","), a["text"])
        card = None
        if out["results"].get("trial"):
            route = Route.model_validate(out["route"])
            t = run_trial(w, c, route)
            card = self.trial_card(sid, chat, w, c, t)["trial"]
        return self.private(sid, chat, both(question, question), key, {
            "text": both(a["text"], a["text"]),
            "basis": [{"label": both("Based on", "Dựa trên"), "value": names.get(k, both(k, k)), "msg": None} for k in a["sources"]],
            "unknown": both("Not known: " + ", ".join(a["missing"]), "Chưa biết: " + ", ".join(a["missing"])) if a["missing"] else None,
            "trial": card, "source": "ai", "route": out["route"],
            "proposed": [x for x in out["results"]["trial"]["proposed"]["lines"]] if card else None,
        }, w.version)

    # ---- views
    def order(self, sid, w, chat):
        c = w.chats[chat]
        last = c.revisions[-1].number if c.revisions else 0
        decided = bool(self.q("SELECT 1 FROM desk_note WHERE s=? AND chat=? AND kind='change_accepted' AND version>=?", digest(sid), chat, last))
        return order_view(w, c, self.voice(sid, chat), decided)

    def timeline(self, sid, w, chat):
        """Messages and private notes in the order they happened, rebuilt from the event log."""
        c = w.chats[chat]
        s = digest(sid)
        by_message, by_version = changes(c)
        texts = {m: (tr, json.loads(sp) if sp else [], via) for m, tr, sp, via in self.q("SELECT message,tr,spans,via FROM desk_text WHERE s=? AND chat=?", s, chat)}
        notes = {}
        for v, kind, body in self.q("SELECT version,kind,body FROM desk_note WHERE s=? AND chat=? ORDER BY rowid", s, chat):
            notes.setdefault(v, []).append({"kind": kind, **(json.loads(body) or {})})
        rows = self.q("SELECT revision,command FROM event WHERE session=? ORDER BY revision", sid)
        offers = {o.sent: {"scope": o.scope, "current": c.current == n} for n, o in enumerate(c.offers)}
        answers = {x.evidence.message: x.decision for x in c.responses}
        last_change = c.revisions[-1] if c.revisions else None
        out = []

        def message(i):
            m = c.messages[i]
            tr, spans, via = texts.get(i, (None, [], None))
            undo = bool(last_change and c.undo and last_change.source == "customer" and last_change.evidence and last_change.evidence.message == i and not c.confirmed)
            out.append({
                "id": f"m{i}", "type": "message", "index": i, "from": m.author, "at": m.at.astimezone(sample.LOCAL).isoformat(),
                "text": m.text, "tr": tr, "spans": spans, "via": via, "pending": i in c.pending, "unresolved": i in c.unresolved,
                "changes": by_message.get(i, []), "can_undo": undo, "offer": offers.get(i), "decision": answers.get(i),
                "can_reread": bool(c.readings) and c.readings[-1].evidence.message == i and i not in c.pending
                and not any(r.evidence.message > i for r in c.responses) and not any(o.sent > i for o in c.offers),
            })

        creates = {"customer", "sent", "offer", "signed_po"}
        log = [(v, json.loads(b)) for v, b in rows]
        mine = [(v, b) for v, b in log if b["chat"] == chat]
        n = len(c.messages) - sum(b["action"]["kind"] in creates for _, b in mine)
        for i in range(n):
            message(i)
        for v, b in log:
            a = b["action"]
            k = a["kind"]
            here = b["chat"] == chat
            if here and k in creates:
                message(n)
                n += 1
            elif here and k in ("workshop", "courier", "stock", "grant", "confirm", "correct", "undo", "reject_change", "cancel", "reopen", "close_support", "reject_reading", "vouch"):
                row = {"id": f"v{v}", "type": "note", "kind": k, "changes": by_version.get(v, [])}
                if k == "workshop":
                    row["text"] = self.workshop_note(w, a)
                elif k == "courier":
                    from datetime import date

                    from ..commerce.wording import day

                    days = [day(date.fromisoformat(x["arrival"])) for x in a["slots"] if x["area"] == (c.order.area or "city")]
                    row["text"] = both("Courier can deliver " + " and ".join(d[1] for d in days), "Bên giao hàng nhận giao " + " và ".join(d[0] for d in days))
                elif k == "stock":
                    from .view import sku_label

                    x = sku_label(w.shop, a["sku"])
                    row["text"] = both(f"Stock count: {a['available']} {x['en']} on the shelf", f"Kiểm kho: còn {a['available']} {x['vi']}")
                elif k == "grant":
                    row["text"] = {"all": both("You’re giving free shipping", "Shop miễn phí ship"), "extra": both("You’ll pay for the extra trip", "Shop chịu phí chuyến thêm"), "none": both("The customer pays for every trip", "Khách trả phí các chuyến")}[a["pay"]]
                elif k == "vouch":
                    row["text"] = both(f"You said you can meet: “{a['text']}”", f"Bạn xác nhận làm được: “{a['text']}”")
                elif k == "confirm":
                    done = next((x for x in c.approvals if x.version == v), None)
                    row["total"] = done.offer.plan.total if done else None
                elif k == "cancel":
                    row["accept"] = a["accept"]
                out.append(row)
            for x in notes.get(v, []):
                out.append({"id": f"n{v}{x['kind']}", "type": "note", **x, "changes": []})
        return out

    @staticmethod
    def workshop_note(w, a):
        from datetime import date

        from ..commerce.wording import day
        from .view import sku_label

        b = w.shop.batches[a["batch"]]
        x = sku_label(w.shop, b.sku)
        if a.get("ready"):
            d = day(date.fromisoformat(a["ready"]))
            return both(f"Workshop: {b.quantity} {x['en']} ready {d[1]}", f"Xưởng: {b.quantity} {x['vi']} xong {d[0]}")
        return both(f"Workshop: no date for {x['en']}", f"Xưởng: chưa có ngày cho {x['vi']}")

    def rejected(self, sid, chat):
        """The merchant called the last reading wrong, so it is theirs to read now."""
        for (b,) in self.q("SELECT command FROM event WHERE session=? ORDER BY revision DESC", sid):
            b = json.loads(b)
            if b["chat"] == chat and b["action"]["kind"] in ("reject_reading", "interpret", "response"):
                return b["action"]["kind"] == "reject_reading"
        return False

    def upset(self, sid, chat, c):
        rows = self.q("SELECT message,body FROM desk_heard WHERE s=? AND chat=?", digest(sid), chat)
        return bool(rows and rows[0][0] == len(c.messages) - 1 and json.loads(rows[0][1])["tone"] == "frustrated")

    def view(self, sid, chat=None):
        w = self.store.read(sid)
        s = digest(sid)
        rows = {r[0]: r for r in self.q("SELECT chat,meta,seen,draft,draft_rev,draft_after,position FROM desk_chat WHERE s=? ORDER BY position", s)}
        chat = chat if chat in w.chats else next(iter(rows), None)
        inbox, selected = [], None
        for k, row in rows.items():
            c = w.chats[k]
            meta = json.loads(row[1])
            order = self.order(sid, w, k)
            last = c.messages[-1] if c.messages else None
            unread = sum(m.author == "customer" for m in c.messages[row[2]:])
            inbox.append({
                "id": k, "name": c.customer.name, "pinned": meta.get("pinned", False), "unread": unread, "draft": bool(row[3].strip()),
                "preview": last.text if last else "", "from": last.author if last else None,
                "at": last.at.astimezone(sample.LOCAL).isoformat() if last else None,
                **inbox_row(c, order, self.upset(sid, k, c)),
            })
            if k == chat:
                held = self.held(sid, k, c)
                pending = c.pending[0] if c.pending else None
                linked = pending is not None and c.messages[pending].reply_to_offer is not None and c.messages[pending].reply_to_offer == c.current
                selected = {
                    "id": k, "name": c.customer.name, **{x: meta.get(x) for x in ("note", "origin", "past", "script", "extras")},
                    "voice": self.voice(sid, k).model_dump(),
                    "draft": {"text": row[3], "revision": row[4], "older": bool(row[3]) and row[5] is not None and any(m.author == "customer" for m in c.messages[row[5]:])},
                    "events": self.timeline(sid, w, k),
                    "order": order,
                    "reply": self.suggestion(sid, w, k, order["options"], order["next"]),
                    "pending": None if pending is None else {
                        "rejected": self.rejected(sid, k),
                        "message": pending, "count": len(c.pending), "answers_offer": linked, "terms": terms_of(c.offers[c.current]) if linked else None,
                        "extra": self.extra(w, c, held) if linked else None, "cues": [CUE_TEXT[x] for x in cues(c.messages[pending].text)],
                        "held": None if not held else self.held_view(w, c, held, linked),
                    },
                    "likely_answered": self.likely_answered(w, k),
                    "private": [{"key": key, "q": json.loads(q), "a": json.loads(b), "old": v != w.version} for key, q, b, v in self.q("SELECT key,q,body,version FROM desk_private WHERE s=? AND chat=? ORDER BY n", s, k)],
                    "starters": [{"id": x["id"], "label": x["label"]} for x in self.starters(w, c, order)],
                }
        inbox.sort(key=lambda r: -r["score"])
        return {
            "version": w.version,
            "ai": {"mode": self.gateway.mode, "model": self.gateway.provider.model if self.gateway.provider else None, **self.spending()},
            "shop": self.shop_view(w),
            "inbox": inbox,
            "chat": selected,
        }

    def spending(self):
        """What the preview may still spend. Only a live model can spend anything."""
        if self.gateway.mode != "live" or not self.gateway.account:
            return {}
        s = self.gateway.account.summary()
        return {"budget": {"left": s["available"], "limit": s["preview"]["limit"]}}

    @staticmethod
    def extra(w, c, held):
        """Words beside the yes, for the merchant to look at before recording it."""
        asked = held["analysis"]["reading"]["questions"] if held else ()
        words, conditional = leftover(c.messages[c.pending[0]].text, c.offers[c.current], w.shop, asked)
        return {"words": words, "conditional": conditional}

    def held_view(self, w, c, held, linked):
        """What the reader understood and why it stopped, in words the merchant can check."""
        from .view import condition

        a = held["analysis"]
        r = a["reading"]
        rows = []
        if r["operations"] and not a["clarification"].strip():
            try:
                from ..commerce.changes import apply

                rows += [{"label": d["label"], "from": d["from"], "to": d["to"]} for d in diffs(c.order, apply(c.order, Change(operations=r["operations"])))]
            except Blocked:
                pass
        terms = [Condition.model_validate(t) for t in r["conditions"] + ((r["permission"] or {}).get("requirements") or [])]
        try:
            from ..commerce.changes import apply

            after = apply(c.order, Change(operations=r["operations"]))
        except Blocked:
            after = c.order
        says = [condition(t, w, after) for t in terms]
        if r["permission"] and r["permission"]["split"]:
            part = any(t.kind == "single" for t in terms)
            says.insert(0, both("More than one delivery is fine, but:", "Giao nhiều lần được, nhưng:") if part else both("More than one delivery is fine for the whole order", "Cả đơn giao nhiều lần cũng được"))
        if r["permission"] and r["permission"]["otherwise_cancel"]:
            says.append(both("Otherwise cancel", "Nếu không thì hủy"))
        says += [both("Drops this condition: " + condition(t, w, c.order)["en"], "Bỏ điều kiện: " + condition(t, w, c.order)["vi"]) for t in c.conditions if t.kind in r.get("released", [])]
        if r["area"]:
            says.append(both(f"Delivery area: {'in the city' if r['area'] == 'city' else 'outside the city'}", f"Khu vực giao: {'nội thành' if r['area'] == 'city' else 'tỉnh'}"))
        says += [both("Asks about " + topic(t)["en"], "Hỏi về " + topic(t)["vi"]) for t in r["questions"]]
        response = a["offer_response"]
        kind = (
            "derived" if held["holds"] == ["derived"]
            else "unclear" if a["clarification"].strip() or not held["attestable"]
            else response if response in ("accept", "refuse") and linked and self.pure(held)
            else "cancel" if r["intent"] == "cancel_request"
            else "withdraws" if response == "revoke" or r.get("withdraws")
            else "masked" if held["holds"] == ["masked"]
            else "terms"
        )
        if response in ("accept", "refuse") and kind not in ("accept", "refuse", "unclear", "derived"):
            kind = "terms"
        return {"kind": kind, "says": says, "changes": rows, "reason": held.get("reason"), "narrowed": bool(held.get("narrowed"))}

    @staticmethod
    def shop_view(w):
        s = w.shop
        colors, sizes = {}, {}
        for x in s.stock.values():
            colors.setdefault(x.variant.product, dict())[x.variant.color] = 1
            sizes.setdefault(x.variant.product, dict())[x.variant.size] = 1
        return {
            "name": s.merchant.name, "today": s.today.isoformat(),
            "products": [
                {"id": k, "name": both(p.name_en or p.name, p.name), "unit": p.unit, "colors": list(colors.get(k, {})), "sizes": list(sizes.get(k, {})), "price": p.price.model_dump()}
                for k, p in s.products.items()
            ],
            "areas": list(s.shipping),
        }

    def search(self, sid, q):
        """Names, messages and translations, without regard to case or accents."""
        w = self.store.read(sid)
        want = fold(q.strip())
        if not want:
            return []
        s = digest(sid)
        out = []
        for k, c in w.chats.items():
            texts = [(i, m.text) for i, m in enumerate(c.messages)]
            texts += self.q("SELECT message,tr FROM desk_text WHERE s=? AND chat=? AND tr IS NOT NULL", s, k)
            hit = next(((i, t) for i, t in sorted(texts, key=lambda x: -x[0]) if want in fold(t)), None)
            if hit or want in fold(c.customer.name):
                out.append({"id": k, "name": want in fold(c.customer.name), "message": hit[0] if hit else None, "text": hit[1] if hit else None})
        return out

