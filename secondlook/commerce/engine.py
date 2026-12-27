"""Pure command transitions over a private copy of a workspace."""

from datetime import UTC, datetime

from .changes import apply, require
from .commands import Command
from .fulfillment import review, violations
from .models import (
    Approval,
    Conversation,
    Message,
    Offer,
    PrivateQuestion,
    Question,
    RecordSource,
    Revision,
    Simulation,
    SuggestedReply,
    Workspace,
)


def append(c, author, text, reply_to_offer=None):
    c.messages.append(
        Message(
            reply_to_offer=reply_to_offer,
            author=author,
            text=text,
            at=datetime.now(UTC),
        )
    )
    return len(c.messages) - 1


def evidence(c, e):
    require(
        c.pending and c.pending[0] == e.message,
        "Read the oldest pending customer message first",
    )
    m = c.messages[e.message]
    require(m.author == "customer" and e.quote in m.text, "Missing customer quote")
    return m


def revise(c, version, order, source, **details):
    if source not in ("undo", "reject"):
        c.undo.append(c.order)
    c.revisions.append(Revision(number=version, order=order, source=source, **details))
    c.current = None


def interpret(c, a, v):
    x = a.reading
    m = evidence(c, x.evidence)
    require(m.text == x.evidence.quote, "Review the complete customer message")
    require(
        not x.area or x.intent == "request", "Only requests may set a delivery area"
    )
    require(
        not x.permission or x.intent in ("request", "confirm"),
        "A question cannot grant permission",
    )
    require(
        not x.unread and x.intent != "unknown",
        "Clarify unread content before continuing",
    )
    require(
        not x.operations or x.intent in ("request", "hypothetical"),
        "Only requests may edit lines",
    )
    require(not x.support or not x.operations, "Separate support and purchase requests")
    if x.intent == "hypothetical":
        require(
            not (x.conditions or x.permission or x.area or x.support or x.preferences),
            "Separate trial from operational facts",
        )
        c.simulations.append(Simulation(base=v - 1, order=apply(c.order, x)))
    else:
        order = apply(c.order, x)
        if x.area:
            order.area = x.area
        if x.operations or x.area:
            revise(c, v, order, "customer", evidence=x.evidence)
        # Replace soft timing preferences only. Binding requirements survive.
        if any(t.kind in ("after", "by", "before") for t in x.conditions):
            c.preferences = [
                p for p in c.preferences if p.topic not in ("delivery_date", "timing")
            ]
        c.conditions.extend(x.conditions)
        if x.permission:
            if x.permission.split and c.po and c.po.single:
                c.po_conflict = True
            c.permissions.append(x.permission)
            c.conditions.extend(x.permission.requirements)
        if x.support:
            c.support.append(x.support)
        if x.intent == "cancel_request":
            c.cancel_requested = True
        c.preferences.extend(x.preferences)
    c.questions.extend(Question(topic=t, evidence=x.evidence) for t in x.questions)
    c.readings.append(x)
    c.pending.pop(0)


def reply(c, version):
    if not c.messages or c.messages[-1].author != "customer":
        return "waiting"
    if c.pending:
        return "reading_required"
    if not c.suggestions:
        return "suggestion_needed"
    return (
        "unverified_suggestion"
        if c.suggestions[-1].base + 1 == version
        else "suggestion_stale"
    )


def accepted(c):
    if c.current is None:
        return False
    return any(x.offer == c.current and x.decision == "accept" for x in c.responses)


def view(w, c):
    r = review(w, c)
    offer = c.offers[c.current] if c.current is not None else None
    if any(q.answered_by is None for q in c.questions):
        r.blockers.append("Send answers to open customer questions")
    if not offer or offer.scope != "full" or not accepted(c):
        r.blockers.append(
            "Send current full terms and obtain explicit customer acceptance"
        )
        if r.options and violations(c, r.options[0]):
            r.blockers.append(
                "CONDITION_OPEN: " + ", ".join(violations(c, r.options[0]))
            )
    elif (
        offer.plan not in r.options
        or offer.shop_version != w.shop.version
        or offer.order != c.order
        or offer.terms != c.conditions
    ):
        r.blockers.append(
            "Recheck supply, prices and conditions and send updated terms"
        )
    else:
        r.next_step = "confirm"
    if c.confirmed and not c.review:
        r.blockers.append("Already confirmed")
        r.next_step = "confirmed"
    elif c.pending:
        r.next_step = "read_message"
    elif r.blockers and r.next_step == "confirm":
        r.next_step = "resolve_blockers"
    elif (
        offer and not accepted(c) and not any(x.offer == c.current for x in c.responses)
    ):
        r.next_step = "await_customer"
    if not r.next_step:
        r.next_step = "resolve_blockers"
    if c.cancel_requested or c.po_conflict or c.support:
        r.next_step = "merchant_review"
    return {
        "version": w.version,
        "conversation": c,
        "order": c.order,
        "review": r,
        "can_confirm": not r.blockers,
        "status": "needs_review"
        if c.review
        else "confirmed"
        if c.confirmed
        else "draft",
        "reply_state": reply(c, w.version),
        "proposed_change": bool(c.confirmed and c.order != c.confirmed.offer.order),
        "condition_status": [
            {
                "requirement": term,
                "status": (
                    "unknown"
                    if not r.options
                    else "renegotiated"
                    if offer
                    and accepted(c)
                    and term.kind in violations(c, offer.plan)
                    and term.kind in ("by", "before", "after", "single")
                    else "unmet"
                    if term.kind in violations(c, offer.plan if offer else r.options[0])
                    else "supported"
                ),
            }
            for term in c.conditions
        ],
        "cancellation_fallback": any(p.otherwise_cancel for p in c.permissions),
    }


def send_offer(w, c, a, v):
    r = review(w, c)
    require(not r.blockers, " / ".join(r.blockers))
    require(a.option < len(r.options), "Select a current delivery option")
    p = r.options[a.option]
    # Fees are grants, never silently waived by accepting a date change.
    conflicts = violations(c, p)
    require(
        not set(conflicts) & {"free_shipping", "no_extra_fee"} or a.scope == "schedule",
        "CONDITION_OPEN: grant required fee relief",
    )
    details = [
        f"{i.id}: {i.quantity} {i.unit} {i.product} {i.color} {i.size}"
        for i in c.order.lines
    ]
    trips = [f"{d.day}: {d.items}" for d in p.drops]
    text = "Proposed delivery to " + c.order.area + " | " + " | ".join(details + trips)
    if a.scope == "full":
        text += f" | VND unit prices {p.prices}, goods {p.goods}, discount {p.discount}, shipping {p.shipping}, total {p.total}"
    else:
        text += " | Schedule only, price and fees pending"
    text += " | Please accept these exact terms."
    sent = append(c, "merchant", text)
    c.current = len(c.offers)
    c.offers.append(
        Offer(
            sent=sent,
            revision=v,
            shop_version=w.shop.version,
            order=c.order,
            plan=p,
            terms=list(c.conditions),
            scope=a.scope,
        )
    )
    for q in c.questions:
        if q.answered_by is None and (
            q.topic == "delivery_date"
            or a.scope == "full"
            and q.topic in ("shipping_fee", "total", "price")
        ):
            q.answered_by = sent


def respond(w, c, a):
    x = a.response
    m = evidence(c, x.evidence)
    require(c.current == x.offer and not accepted(c), "No matching unanswered offer")
    require(
        m.reply_to_offer == x.offer, "Require a customer reply linked to this offer"
    )
    o = c.offers[x.offer]
    require(
        o.sent + 1 == x.evidence.message and x.evidence.quote == m.text,
        "Require a direct, complete customer response",
    )
    require(
        o.shop_version == w.shop.version and o.plan in review(w, c).options,
        "Stale offer",
    )
    c.responses.append(x)
    c.pending.pop(0)
    c.questions.extend(Question(topic=t, evidence=x.evidence) for t in a.questions)
    if x.decision == "refuse":
        c.current = None


def business(w, a):
    s = w.shop
    if a.kind == "workshop":
        require(a.batch in s.batches, "Unknown batch")
        b = s.batches[a.batch]
        require(
            not a.unavailable or a.ready is None,
            "Unavailable batches cannot have a ready date",
        )
        b.unavailable = a.unavailable
        b.ready, b.source = a.ready, a.source
    elif a.kind == "courier":
        s.slots = a.slots
    elif a.kind == "price":
        require(a.product in s.products, "Unknown product")
        s.products[a.product].price = a.price
    elif a.kind == "stock":
        require(a.sku in s.stock, "Unknown SKU")
        s.stock[a.sku].available = a.available
    else:
        return False
    key = (
        a.kind
        + "/"
        + str(getattr(a, "batch", getattr(a, "sku", getattr(a, "product", "slots"))))
    )
    s.records[key] = RecordSource(
        at=datetime.now(UTC), merchant=s.merchant.id, revision=w.version
    )
    s.version += 1
    for c in w.chats.values():
        c.current = None
        if c.confirmed:
            c.review = True
    return True


def transition(state: Workspace, cmd: Command):
    require(cmd.expected == state.version, "STALE: reload workspace")
    w = state.model_copy(deep=True)
    w.version += 1
    v = w.version
    a = cmd.action
    k = a.kind
    if k == "open":
        require(cmd.chat not in w.chats, "Conversation exists")
        w.chats[cmd.chat] = Conversation(customer=a.customer)
        return w
    require(cmd.chat in w.chats, "Unknown conversation")
    c = w.chats[cmd.chat]
    if business(w, a):
        return w
    if (
        k in ("customer", "sent", "signed_po", "correct", "undo", "grant")
        and c.confirmed
    ):
        c.review = True
    if k == "customer":
        require(
            a.reply_to_offer is None or c.current == a.reply_to_offer,
            "Unmatched customer reply",
        )
        c.pending.append(append(c, "customer", a.text, a.reply_to_offer))
    elif k == "interpret":
        interpret(c, a, v)
        c.current = None
    elif k == "response":
        respond(w, c, a)
    elif k == "sent":
        i = append(c, "merchant", a.text)
        for j in a.answers:
            require(
                0 <= j < len(c.questions) and c.questions[j].answered_by is None,
                "Unknown or answered question",
            )
            c.questions[j].answered_by = i
        c.current = None
    elif k == "private":
        c.private.append(PrivateQuestion(text=a.text, base=v - 1))
    elif k == "draft":
        c.draft = a.text
    elif k == "suggest":
        c.suggestions.append(SuggestedReply(text=a.text, base=v - 1))
    elif k == "simulate":
        c.simulations.append(Simulation(base=v - 1, order=apply(c.order, a.change)))
    elif k == "signed_po":
        append(c, "signed_po", a.text)
        c.po = a.terms
        c.po_conflict = False
        c.current = None
    elif k == "correct":
        revise(
            c, v, apply(c.order, a.correction), "merchant", reason=a.correction.reason
        )
    elif k == "undo":
        require(c.undo, "No draft change to undo")
        revise(c, v, c.undo.pop(), "undo")
    elif k == "reject_change":
        require(c.confirmed and c.review, "No proposed change")
        revise(c, v, c.confirmed.offer.order, "reject")
        c.undo.clear()
    elif k == "grant":
        c.grant = a.pay
        c.current = None
    elif k == "offer":
        send_offer(w, c, a, v)
    elif k == "confirm":
        blockers = view(w, c)["review"].blockers
        require(not blockers, " / ".join(blockers))
        c.confirmed = Approval(
            version=v,
            offer=c.offers[c.current],
            acceptance=c.responses[-1],
            merchant=w.shop.merchant.id,
        )
        c.approvals.append(c.confirmed)
        c.review = False
        c.undo.clear()
        # Reservations become visible as a single snapshot. Invalidate competing offers.
        for other in w.chats.values():
            if other is not c:
                other.current = None
    return w
