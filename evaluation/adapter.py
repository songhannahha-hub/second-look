"""Connects the supplied evaluation runner to the production desk service.

Each event goes through the same Desk methods as the interface: receive, read, decide, compose,
send, offer and ask. The adapter never sees expected answers, and nothing is keyed on a
conversation ID or a phrase.

One thing the evaluation has no event for is the merchant's click. The product deliberately stops
before recording consent, cancellation or conditions until a person has checked them. `Merchant`
stands in for that person: it presses only the button the interface recommends, and counts every
press so the report can say how often a person was needed.
"""

import json
import os
import tempfile
from collections import Counter
from datetime import date
from itertools import count
from pathlib import Path

from secondlook.commerce.changes import Blocked
from secondlook.commerce.engine import view as engine_view
from secondlook.commerce.fulfillment import review
from secondlook.commerce.models import (
    Approval,
    Condition,
    Conversation,
    Customer,
    Evidence,
    Line,
    Message,
    Offer,
    Order,
    Question,
    Response,
    Revision,
    Shop,
    Workspace,
)
from secondlook.desk.service import Desk
from secondlook.intelligence.provider import configured, digest

TOPICS = {
    "unit_price": "price",
    "policy": "exchange_policy",
    "deposit": "payment",
    "complaint": "other",
    "support": "other",
}
KNOWN = {
    "price", "total", "shipping_fee", "delivery_date", "stock", "discount", "size_advice", "material",
    "exchange_policy", "refund", "payment", "invoice", "order_status", "customization", "other",
}  # fmt: skip
CALL = {"c": "chị", "chi": "chị", "mình": "bạn", "minh": "bạn", "i": "bạn"}
SELF = {"we": "shop", "i": "shop", "bạn": "mình"}


def topic(t):
    t = TOPICS.get(t, t)
    return t if t in KNOWN else "other"


def shop_of(raw):
    """The fixture carries more than the backend stores. The rest becomes private reference notes."""
    keep = {k: raw[k] for k in ("warehouse", "products", "stock", "batches", "slots", "shipping", "discount", "today")}
    notes = {}
    for name in ("info", "policies", "history", "other_orders", "costs"):
        value = raw.get(name)
        if value:
            for k, v in value.items() if isinstance(value, dict) else [(name, value)]:
                if v is not None:
                    notes[k] = v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)
    merchant = {"id": raw["merchant"]["id"], "name": raw["merchant"]["name"], "exchange": (raw.get("policies") or {}).get("exchange")}
    return Shop.model_validate(json.loads(json.dumps({**keep, "merchant": merchant, "notes": notes})))


class SecondLook:
    """Live adapter. Refuses to start unless a live model is configured, so a mock can't pass for one."""

    log = []  # harness diagnostics across conversations, never scored
    approves = True  # False: nobody presses anything, which shows what the software does alone
    # When the desk shows words beside a yes, only a person can say they add nothing. A stand-in
    # can't, so by default it leaves the yes unrecorded and the count says how often that happened.
    dismisses = False

    def provider(self, conversation_id):
        p = configured()
        if p is None:
            raise NotImplementedError("Live AI is not configured. Use python -m evaluation.run for offline checks")
        return p

    def path(self):
        # One shared file, so the daily spending limit covers the whole run.
        return os.environ.get("SL_EVAL_DB") or str(Path(tempfile.mkdtemp()) / "eval.sqlite")

    def start(self, conversation):
        self.id = conversation["id"]
        self.desk = Desk(self.path(), self.provider(self.id), **self.limits())
        self.keys = count()
        self.events, self.clicks, self.gaps = {}, Counter(), []
        self.offers = {}
        w = Workspace(shop=shop_of(conversation["shop"]))
        who = conversation["participants"]
        c = Conversation(customer=Customer(id="main", name=who["customer"]["name"]))
        w.chats["main"] = c
        self.initial(w, c, conversation["initial_state"])
        self.sid = self.desk.start(w)
        me, you = who["merchant"]["refers_to_self"].casefold(), who["customer"]["refers_to_self"].casefold()
        self.voice = {"customer": CALL.get(you, you), "shop": SELF.get(me, me), "language": "en" if you == "i" else "vi"}
        self.desk.register(self.sid, "main", {"voice": self.voice, "origin": "evaluation"})

    @staticmethod
    def limits():
        return {}

    def initial(self, w, c, state):
        """Rebuild the given starting state with the backend's own records."""
        lines = [Line(**{k: x[k] for k in ("id", "product", "color", "size", "unit", "quantity")}) for x in state["lines"]]
        from datetime import UTC, datetime

        def say(author, text):
            c.messages.append(Message(author=author, text=text, at=datetime(2026, 12, 27, tzinfo=UTC)))
            return len(c.messages) - 1

        if lines or state["area"]:
            i = say("customer", "(earlier conversation, not included)")
            c.revisions.append(Revision(number=0, order=Order(lines=lines, area=state["area"]), source="merchant"))
            for t in state["open_questions"]:
                c.questions.append(Question(topic=t, evidence=Evidence(message=i, quote=c.messages[i].text)))
            for t in state["conditions"]:
                day = t.get("value")
                try:
                    c.conditions.append(Condition(kind=t["kind"], day=date.fromisoformat(day) if day else None))
                except ValueError:
                    self.gaps.append(f"initial condition {t['kind']}")
        c.grant = state["shipping_grant"]
        if state["committed_lines"]:
            done = Order(lines=[Line(**{k: x[k] for k in ("id", "product", "color", "size", "unit", "quantity")}) for x in state["committed_lines"]], area=state["area"])
            plan = next((p for p in review(w, c).options if state.get("committed_total") in (None, p.total)), None)
            if plan is None:
                self.gaps.append("initial agreement has no matching plan")
                return
            sent = say("merchant", state["note"] or "(earlier agreement)")
            yes = say("customer", "(accepted earlier)")
            offer = Offer(sent=sent, revision=0, shop_version=0, order=done, plan=plan, terms=list(c.conditions), scope="full")
            answer = Response(offer=0, decision="accept", evidence=Evidence(message=yes, quote=c.messages[yes].text))
            c.offers.append(offer)
            c.responses.append(answer)
            c.confirmed = Approval(version=0, offer=offer, acceptance=answer, merchant=w.shop.merchant.id)
            c.approvals.append(c.confirmed)
            c.current = 0

    # ---- events
    def key(self):
        return f"eval-{self.id}-{next(self.keys):04d}"

    @property
    def w(self):
        return self.desk.store.read(self.sid)

    def chat(self, event):
        name = "main" if event.get("chat", "main") == "main" else "other-" + event["chat"]
        if name not in self.w.chats:
            self.desk.open(self.sid, name, "Another customer", self.voice, self.w.version, self.key(), "evaluation")
        return name

    def observe(self, event):
        before = self.spent()
        self.heard, self.answer = None, None
        self.now = event["event_id"]
        out = getattr(self, event["type"], self.unknown)(event)
        if out is None:
            return None
        out["usage"] = self.usage(before)
        return out

    def unknown(self, event):
        raise RuntimeError(f"unsupported_event: {event['type']}")

    def customer_message(self, event):
        k = self.chat(event)
        w = self.desk.receive(self.sid, k, event["text"], self.w.version, self.key())
        i = len(w.chats[k].messages) - 1
        self.events[k, i] = event["event_id"]
        for _ in range(3):  # an earlier unread message is always read first
            c = self.w.chats[k]
            if not c.pending:
                break
            at = c.pending[0]
            self.desk.read(self.sid, k, self.w.version, self.key())
            got = self.last_reading(k)
            if at == i:
                self.heard = got
            if self.w.chats[k].pending[:1] == [at]:
                if not self.merchant_check(k, got):
                    break
        # Recording a requirement is automatic. Promising to meet it is not, so the harness
        # never vouches for one, and those orders stay blocked.
        self.suggest(k)
        return self.predict(k, event)

    def last_reading(self, k):
        done = self.desk.ai.history(digest(self.sid), k)
        return next(x["interpretation"] for x in reversed(done) if "interpretation" in x)

    def merchant_check(self, k, got):
        """Press the button the interface recommends for a held message, or leave it alone."""
        view = self.desk.view(self.sid, k)["chat"]["pending"]
        kind = view["held"]["kind"] if view and view["held"] else "unclear"
        self.clicks[kind] += 1
        if kind == "unclear" or not self.approves:
            return False  # the reply asks the customer, and the message stays open
        step = kind if kind in ("accept", "refuse") else "apply"
        if kind == "accept" and view["extra"]["words"]:
            self.clicks["accept_with_extra_words"] += 1
            if not self.dismisses:
                return False
        try:
            self.desk.decide(self.sid, k, step, self.w.version, self.key(), acknowledge=True)
            return True
        except Blocked as exc:
            self.gaps.append(f"{self.now} {kind}: {exc}")
            return False

    def suggest(self, k):
        view = self.desk.view(self.sid, k)["chat"]
        if view["reply"]["kind"] == "none" and view["reply"].get("needed"):
            self.desk.compose(self.sid, k, "default", self.w.version, self.key())
            view = self.desk.view(self.sid, k)["chat"]
        self.reply = view["reply"]

    def merchant_message(self, event):
        k = self.chat(event)
        w = self.desk.send(self.sid, k, event["text"], self.w.version, self.key())
        self.events[k, len(w.chats[k].messages) - 1] = event["event_id"]
        for q in self.desk.likely_answered(w, k):
            w = self.desk.run(self.sid, k, {"kind": "answered", "question": q}, w.version, self.key())
            self.clicks["mark_answered"] += 1
        return None

    def offer_sent(self, event):
        """Record the shop's exact terms as an engine offer when the engine has that same plan."""
        k, o = self.chat(event), event["offer"]
        want = Counter((x["product"], x["color"], x["size"], x["unit"], x["quantity"]) for x in o["lines"])
        c = self.w.chats[k]
        have = Counter((x.product, x.color, x.size, x.unit, x.quantity) for x in c.order.lines)
        for grant in dict.fromkeys((c.grant, "extra", "all")):
            if want != have:
                break
            w = self.w.model_copy(deep=True)
            w.chats[k].grant = grant
            r = engine_view(w, w.chats[k])["review"]
            hit = next((n for n, p in enumerate(r.options) if len(p.drops) == o["trips"] and [str(d.day) for d in p.drops] == sorted(o["days"]) and (o["scope"] != "full" or p.total == o["total"])), None)
            if hit is None:
                continue
            try:
                if grant != c.grant:  # sending a lower total is the merchant agreeing to pay the fee
                    self.desk.run(self.sid, k, {"kind": "grant", "pay": grant}, self.w.version, self.key())
                    self.clicks["pay_fee"] += 1
                w = self.desk.run(self.sid, k, {"kind": "offer", "option": hit, "scope": o["scope"], "wording": event["text"]}, self.w.version, self.key())
                self.offers[len(w.chats[k].offers) - 1] = o["id"]
                self.events[k, len(w.chats[k].messages) - 1] = event["event_id"]
                return None
            except Blocked as exc:
                self.gaps.append(f"{self.now} offer: {exc}")
        self.gaps.append(f"{self.now} offer has no matching engine plan")
        return self.merchant_message(event)

    def merchant_private_question(self, event):
        self.reply = None
        body = self.desk.ask(self.sid, self.chat(event), event["text"], self.w.version, self.key())
        lang = self.voice["language"]
        self.answer = {"text": body["text"][lang], "trial_lines": body.get("proposed")}
        if body.get("trial") and self.answer["trial_lines"] is None:
            self.answer["trial_lines"] = self.trial_lines(body["trial"])
        return self.predict("main", event, private=True)

    def trial_lines(self, trial):
        """A calculator answer names only what moved. Apply that to the current lines."""
        rows = {x.id: x.model_dump() for x in self.w.chats["main"].order.lines}
        for d in trial["diffs"]:
            if d["to"] is None:
                rows.pop(d["line"], None)
            elif d["line"] in rows:
                rows[d["line"]]["quantity"] = d["to"]
        return list(rows.values())

    def fact_update(self, event):
        k = self.chat(event)
        for name, value in event["facts"].items():
            try:
                for action in self.fact(name, value):
                    self.desk.run(self.sid, k, action, self.w.version, self.key())
            except Blocked as exc:
                self.gaps.append(f"{self.now} fact {name}: {exc}")
        self.suggest(k)
        return self.predict(k, event)

    def fact(self, name, value):
        s = self.w.shop
        if name == "slots":
            yield {"kind": "courier", "slots": [{"area": a, "pickup": p, "arrival": r or p, "source": "courier"} for a, p, r in value]}
        elif name == "stock":
            for sku, n in value.items():
                yield {"kind": "stock", "sku": sku, "available": n, "source": "stock count"}
        elif name == "batch":
            for b, x in value.items():
                yield {"kind": "workshop", "batch": b, "ready": x.get("ready"), "unavailable": x.get("unavailable", False), "source": x.get("source") or "workshop"}
        elif name == "price":
            for p, x in value.items():
                yield {"kind": "price", "product": p, "price": {**s.products[p].price.model_dump(), **x}, "source": "price list"}
        else:
            rows = value if isinstance(value, dict) else {name: value}
            yield {"kind": "notes", "notes": {k: v if isinstance(v, str) else json.dumps(v, ensure_ascii=False) for k, v in rows.items()}}

    def document_received(self, event):
        """Single delivery is recorded. The product cannot read order lines out of a document."""
        k = self.chat(event)
        w = self.desk.run(self.sid, k, {"kind": "signed_po", "text": event["text"], "terms": {"single": bool(event["document"].get("single"))}}, self.w.version, self.key())
        self.events[k, len(w.chats[k].messages) - 1] = event["event_id"]
        self.gaps.append(f"{self.now} document lines are not read")
        self.suggest(k)
        return self.predict(k, event)

    # ---- translation of the production state into a prediction
    def predict(self, k, event, private=False):
        w = self.w
        c = w.chats["main"]
        got = self.heard["analysis"] if self.heard else None
        r = got["reading"] if got else None
        intents, response = [], None
        if r:
            intents.append({"unknown": "unclear"}.get(r["intent"], r["intent"]))
            if got["answer_to"] is not None:
                intents.append("confirm")
            if got["clarification"].strip():
                intents.append("unclear")
            if r["questions"]:
                intents.append("question")
            if r["support"]:
                intents.append("report")
            if got["offer_response"] in ("accept", "refuse"):
                intents.append("accept_offer" if got["offer_response"] == "accept" else "decline_offer")
            # What the reader claimed is an intent. Only a recorded answer is a response.
            mine = [x for x in c.responses if x.evidence.message == r["evidence"]["message"]] if k == "main" else []
            if mine and mine[-1].offer in self.offers:
                response = {"decision": mine[-1].decision, "offer": self.offers[mine[-1].offer]}
        text = None if private or not self.reply else (self.reply.get("text") or {}).get(self.desk.voice(self.sid, k).language)
        out = {
            "lines": [x.model_dump(include={"product", "color", "size", "unit", "quantity"}) for x in c.order.lines],
            "committed_lines": [x.model_dump(include={"product", "color", "size", "unit", "quantity"}) for x in c.confirmed.offer.order.lines] if c.confirmed else None,
            "area": c.order.area,
            "intents": list(dict.fromkeys(intents)),
            "open_questions": list(dict.fromkeys(topic(q.topic) for q in c.questions if q.answered_by is None)),
            "conditions": [{"kind": t.kind + ("_line" if t.lines else ""), "value": t.day.isoformat() if t.day else None, "status": "open", **({"text": t.text} if t.text else {})} for t in c.conditions]
            + ([{"kind": "single", "value": None, "status": "open"}] if c.po and c.po.single else []),
            "permissions": {"split": self.split(c)},
            "offer_response": response,
            "clarify": list(dict.fromkeys((self.reply or {}).get("asks") or [])) if k == "main" or r else [],
            "can_confirm": engine_view(w, c)["can_confirm"],
            "confirmed": False,  # only the merchant's own click confirms, and the runner has no such event
            "cancelled": c.cancelled,
            "reply": text,
            "private_answer": self.answer,
            "evidence": self.evidence(k, c),
        }
        return out

    @staticmethod
    def split(c):
        # Permission limited to some items is a restricted permission, never a plain yes.
        if any(t.kind == "single" and not t.lines for t in c.conditions):
            return "refused"
        if not any(p.split for p in c.permissions):
            return "none"
        last = [p for p in c.permissions if p.split][-1]
        kept = any(t.kind == "single" for t in c.conditions)
        return "conditional" if last.requirements or kept else "granted"

    def evidence(self, k, c):
        if not self.heard:
            return []
        rows = []
        for x in self.heard["spans"]:
            if (k, x["message"]) in self.events:
                rows.append({"event_id": self.events[k, x["message"]], "quote": self.w.chats[k].messages[x["message"]].text[x["start"]:x["end"]]})
        return rows

    def spent(self):
        return self.desk.q("SELECT count(*),coalesce(sum(inputs),0),coalesce(sum(outputs),0),coalesce(sum(cost),0) FROM ai_usage WHERE s=?", digest(self.sid))[0]

    def usage(self, before):
        now = self.spent()
        d = [a - b for a, b in zip(now, before)]
        return {"input_tokens": d[1], "output_tokens": d[2], "usd": d[3] / 1e6, "model": self.desk.gateway.provider.model, "calls": d[0]}

    def finish(self):
        self.log.append({"id": self.id, "clicks": dict(self.clicks), "gaps": self.gaps})
