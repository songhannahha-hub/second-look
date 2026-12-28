"""Pure command transitions over a private copy of a workspace."""

from datetime import UTC, datetime

from .changes import apply, require
from .commands import Command
from .fulfillment import broken, review, scoped_out, violations
from .models import (
    Approval,
    Conversation,
    Message,
    Offer,
    PrivateQuestion,
    Question,
    RecordSource,
    Release,
    Rescoped,
    Revision,
    Simulation,
    SuggestedReply,
    Withdrawn,
    Workspace,
)
from .scope import follow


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


def carry(c, operations, order, message=None):
    """Terms follow their goods through a move. A message index means the customer moved them."""
    kept = []
    for t in c.conditions:
        now = follow(t, operations, order, customer=message is not None)
        if now is None:
            c.released.append(Release(condition=t, message=message, gone=True))
        else:
            kept.append(now)
        if now != t:
            c.rescoped.append(Rescoped(depth=len(c.undo), before=t, after=now))
    c.conditions = kept


def restore(c, depth):
    """Undo what carry did for every order change from this depth on."""
    while c.rescoped and c.rescoped[-1].depth >= depth:
        x = c.rescoped.pop()
        if x.after is None:
            c.conditions.append(x.before)
            c.released = [r for r in c.released if not (r.gone and r.condition == x.before)]
        elif x.after in c.conditions:
            c.conditions[c.conditions.index(x.after)] = x.before


def step_back(c):
    restore(c, len(c.undo))
    return c.undo.pop()


def upheld(w, c, offer):
    """Does this exact plan still hold? Prices, dates, fees and stock are all part of it."""
    probe = c.model_copy(
        update={
            "revisions": [Revision(number=0, order=offer.order, source="merchant")],
            "pending": [],
            "support": [],
            "cancel_requested": False,
            "po_conflict": False,
        }
    )
    return offer.plan in review(w, probe, own=c).options


def recheck(w, *skip):
    """Withdraw only the offers and approvals that a new fact or hold really affects."""
    for c in w.chats.values():
        if any(c is s for s in skip):
            continue
        if c.current is not None and not upheld(w, c, c.offers[c.current]):
            c.current = None
        if c.confirmed and not upheld(w, c, c.confirmed.offer):
            c.review, c.recheck = True, False


def material(x):
    """A reading that can alter what was agreed. A thank-you or a question cannot."""
    return bool(
        x.operations
        or x.area
        or x.conditions
        or x.permission
        or x.support
        or x.released
        or x.withdraws
        or x.unresolved
        or x.preferences
        or x.intent == "cancel_request"
    )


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
    require(
        not x.unresolved or x.intent == "report" and not (x.operations or x.settles),
        "An unclear message cannot change anything",
    )
    require(set(x.settles) <= set(c.unresolved), "That message is not waiting")
    if x.intent == "hypothetical":
        require(
            not (
                x.conditions
                or x.permission
                or x.area
                or x.support
                or x.preferences
                or x.released
                or x.withdraws
            ),
            "Separate trial from operational facts",
        )
        c.simulations.append(Simulation(base=v - 1, order=apply(c.order, x)))
    else:
        order = apply(c.order, x)
        if x.area:
            order.area = x.area
        if x.operations or x.area:
            revise(c, v, order, "customer", evidence=x.evidence)
            carry(c, x.operations, order, x.evidence.message)
        terms = [*x.conditions, *(x.permission.requirements if x.permission else [])]
        require(
            {i for t in terms for i in t.lines} <= {row.id for row in order.lines},
            "Clarify which items this applies to",
        )
        # Taking back a yes, or asking for one delivery after all, ends an earlier permission.
        if x.withdraws or any(t.kind == "single" and not t.lines for t in terms):
            c.withdrawn += [
                Withdrawn(permission=p, message=x.evidence.message)
                for p in c.permissions
                if p.split
            ]
            c.permissions = [p for p in c.permissions if not p.split]
        if x.operations:
            c.cancelled = False
        for kind in x.released:
            dropped = [t for t in c.conditions if t.kind == kind]
            require(dropped, "The customer has no such condition to drop")
            c.conditions = [t for t in c.conditions if t.kind != kind]
            c.vouched = [t for t in c.vouched if t.kind != kind]
            c.released += [
                Release(condition=t, message=x.evidence.message) for t in dropped
            ]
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
    if material(x):
        c.current = None
        if c.confirmed:
            c.review, c.recheck = True, False
    elif not accepted(c):
        c.current = None
    if c.recheck and not c.pending:
        c.review = c.recheck = False


def reject_reading(c, v):
    """Take back a wrong reading. The message returns to the queue, so nothing it said is lost."""
    require(c.readings, "No reading to take back")
    x = c.readings[-1]
    i = x.evidence.message
    require(
        i not in c.pending
        and not any(r.evidence.message > i for r in c.responses)
        and not any(o.sent > i for o in c.offers),
        "Only the latest reading can be taken back",
    )
    n = len(x.conditions) + (len(x.permission.requirements) if x.permission else 0)
    if x.intent != "hypothetical":
        if n:
            c.conditions = c.conditions[:-n]
        back = [r for r in c.released if r.message == i and not r.gone]
        c.conditions += [r.condition for r in back]
        c.released = [r for r in c.released if r.message != i or r.gone]
        if x.permission:
            c.permissions.pop()
            c.po_conflict = False
        c.permissions += [p.permission for p in c.withdrawn if p.message == i]
        c.withdrawn = [p for p in c.withdrawn if p.message != i]
        if x.support:
            c.support = c.support[:-1]
        if x.intent == "cancel_request":
            c.cancel_requested = False
        if x.preferences:
            c.preferences = c.preferences[: -len(x.preferences)]
        last = c.revisions[-1] if c.revisions else None
        if x.operations or x.area:
            require(
                last and last.evidence and last.evidence.message == i and c.undo,
                "The order was edited after this reading. Undo that first",
            )
            revise(c, v, step_back(c), "reject")
    c.questions = [q for q in c.questions if q.evidence.message != i]
    c.readings.pop()
    c.pending.insert(0, i)
    c.current = None
    if c.confirmed:
        done = c.confirmed.offer
        c.recheck = c.order == done.order and c.conditions == done.terms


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
    if c.unresolved:
        r.blockers.append("Settle an unclear customer message")
    if not offer or offer.scope != "full" or not accepted(c):
        r.blockers.append(
            "Send current full terms and obtain explicit customer acceptance"
        )
        if r.options and violations(c, r.options[0]):
            r.blockers.append(
                "CONDITION_OPEN: " + ", ".join(violations(c, r.options[0]))
            )
    elif (
        # A plan carries its prices, fees, dates and holds. An unrelated shop update
        # leaves it in the current options, so an agreement about it still stands.
        offer.plan not in r.options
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
                    else "supported"
                    if term.kind == "other" and term in c.vouched
                    else "renegotiated"
                    if offer
                    and accepted(c)
                    and term in broken(c, offer.plan)
                    and term.kind in ("by", "before", "after", "single")
                    else "unmet"
                    if term in broken(c, offer.plan if offer else r.options[0])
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
        not scoped_out(c, p, r.options),
        "CONDITION_OPEN: another schedule keeps what the customer asked for these items",
    )
    require(
        not set(conflicts) & {"free_shipping", "no_extra_fee"} or a.scope == "schedule",
        "CONDITION_OPEN: grant required fee relief",
    )
    require(
        "other" not in conflicts,
        "CONDITION_OPEN: check the customer's own requirement first",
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
    text = a.wording or text + " | Please accept these exact terms."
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
    require(o.plan in review(w, c).options, "Stale offer")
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
    elif a.kind == "notes":
        # Reference notes inform the merchant only. No offer or approval depends on them.
        s.notes = {**s.notes, **a.notes}
        return True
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
    recheck(w)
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
    if k in ("signed_po", "correct", "undo", "grant") and c.confirmed:
        c.review, c.recheck = True, False
    if k == "customer":
        # Unread until interpreted. A thank-you then leaves the approval alone.
        if c.confirmed and not c.review:
            c.review = c.recheck = True
        require(
            a.reply_to_offer is None or c.current == a.reply_to_offer,
            "Unmatched customer reply",
        )
        c.pending.append(append(c, "customer", a.text, a.reply_to_offer))
    elif k == "interpret":
        interpret(c, a, v)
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
        # A new message replaces an unanswered offer. It cannot alter accepted terms.
        if not accepted(c):
            c.current = None
    elif k == "answered":
        said = [i for i, m in enumerate(c.messages) if m.author == "merchant"]
        require(
            a.question < len(c.questions)
            and c.questions[a.question].answered_by is None,
            "Unknown or answered question",
        )
        q = c.questions[a.question]
        require(
            said and said[-1] > q.evidence.message,
            "Send an answer before marking this question answered",
        )
        q.answered_by = said[-1]
    elif k == "cancel":
        require(c.cancel_requested, "No cancellation request to decide")
        c.cancel_requested = False
        c.current = None
        if a.accept:
            c.cancelled = True
            c.confirmed = None
            c.review = c.recheck = False
            c.undo.clear()
            c.rescoped.clear()
        elif c.confirmed:
            # They asked to leave, so the earlier yes no longer counts.
            c.review, c.recheck = True, False
    elif k == "vouch":
        # The merchant says it can be met. The next offer states it, and the customer still
        # has to accept that offer.
        term = next(
            (t for t in c.conditions if t.kind == "other" and t.text == a.text), None
        )
        require(term and term not in c.vouched, "No such open requirement")
        c.vouched.append(term)
        c.current = None
    elif k == "settle":
        require(a.message in c.unresolved, "That message is not waiting")
        next(r for r in c.readings if r.evidence.message == a.message).unresolved = False
        c.current = None
    elif k == "reopen":
        require(c.cancelled, "The order is not cancelled")
        c.cancelled = False
    elif k == "close_support":
        require(c.support, "No after-sales case is open")
        c.support_closed += c.support
        c.support = []
    elif k == "reject_reading":
        reject_reading(c, v)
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
        order = apply(c.order, a.correction)
        revise(c, v, order, "merchant", reason=a.correction.reason)
        carry(c, a.correction.operations, order)
    elif k == "undo":
        require(c.undo, "No draft change to undo")
        revise(c, v, step_back(c), "undo")
    elif k == "reject_change":
        require(c.confirmed and c.review, "No proposed change")
        restore(c, 0)
        revise(c, v, c.confirmed.offer.order, "reject")
        c.undo.clear()
    elif k == "grant":
        c.grant = a.pay
        c.fee_decided = True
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
        c.review = c.recheck = False
        c.undo.clear()
        c.rescoped.clear()
        # Reservations become visible as a single snapshot. Withdraw offers that no longer fit.
        recheck(w, c)
    return w
