"""Enumerate one trip and earliest feasible two-trip alternatives."""

from collections import Counter
from itertools import combinations

from pydantic import Field

from .models import Conversation, Drop, Model, Plan, Workspace
from .scope import covers


class Review(Model):
    blockers: list[str] = Field(default_factory=list)
    options: list[Plan] = Field(default_factory=list)
    shortages: dict[str, int] = Field(default_factory=dict)
    next_step: str = ""


def violations(c, plan):
    """The kinds of condition a plan doesn't meet."""
    return [x.kind for x in broken(c, plan)]


def broken(c, plan):
    """The customer's conditions a plan doesn't meet. A scoped term looks only at its own lines."""
    fee = plan.shipping
    out = []
    for x in c.conditions:
        if x.kind == "other":
            bad = x not in c.vouched
        elif x.kind == "free_shipping":
            bad = fee
        elif x.kind == "no_extra_fee":
            bad = len(plan.drops) > 1 and c.grant == "none" and fee
        else:
            days = [d.day for d in plan.drops if covers(x, d.items)]
            # A term whose lines are missing from the plan can't be shown to hold.
            bad = not days or {
                "single": lambda d=days: len(d) > 1,
                "after": lambda d=days, x=x: d[0] <= x.day,
                "before": lambda d=days, x=x: d[-1] >= x.day,
                "by": lambda d=days, x=x: d[-1] > x.day,
            }[x.kind]()
        if bad:
            out.append(x)
    return out


def scoped_out(c, plan, options):
    """Terms for part of the order that this plan breaks although another plan keeps them."""
    mine = [t for t in broken(c, plan) if t.lines]
    best = min(
        ([t for t in broken(c, p) if t.lines] for p in options), key=len, default=[]
    )
    return mine if len(mine) > len(best) else []


def review(w: Workspace, c: Conversation, own: Conversation | None = None) -> Review:
    """Pass own when c is a hypothetical copy, so its real holds are not counted twice."""
    s = w.shop
    order = c.order
    r = Review()
    if c.cancelled:
        r.blockers.append("Order cancelled")
    if c.po_conflict:
        r.blockers.append("Resolve conflicting split request with signed PO owner")
    if c.pending:
        r.blockers.append("Read or clarify pending messages")
    if c.cancel_requested:
        r.blockers.append("Resolve cancellation request with customer")
    if c.support:
        r.blockers.append("Review after-sales case separately")
    if not order.lines:
        r.blockers.append("Add order lines")
    if c.po and c.po.lines is not None and c.po.lines != order.lines:
        r.blockers.append("Obtain signed revision for changed lines")
    if order.area not in s.shipping:
        r.blockers.append("Verify shipping area")
    variants = {
        (v.variant.product, v.variant.color, v.variant.size): k
        for k, v in s.stock.items()
    }
    keys = {}
    counts = Counter()
    for x in order.lines:
        key = variants.get((x.product, x.color, x.size))
        if not key or x.unit != s.products[x.product].unit:
            r.blockers.append(f"Resolve product, color, size and unit for {x.id}")
        else:
            keys[x.id] = key
            counts[x.product] += x.quantity
    if not keys or len(keys) != len(order.lines):
        return r
    prices = {}
    for x in order.lines:
        p = s.products[x.product].price
        prices[x.id] = p.wholesale if counts[x.product] >= p.threshold else p.retail
    goods = sum(x.quantity * prices[x.id] for x in order.lines)
    discount = (
        min(s.discount.amount, goods)
        if s.discount and goods >= s.discount.minimum
        else 0
    )
    free = Counter({"stock/" + k: v.available for k, v in s.stock.items()})
    free.update({"batch/" + k: v.quantity for k, v in s.batches.items()})
    for other in w.chats.values():
        if other is not c and other is not own and other.confirmed:
            free.subtract(other.confirmed.offer.plan.holds)
    demand = Counter()
    for x in order.lines:
        demand[keys[x.id]] += x.quantity
    r.shortages = {
        k: n - max(0, free["stock/" + k])
        for k, n in demand.items()
        if n > free["stock/" + k]
    }
    unknown = False
    for k, n in r.shortages.items():
        lots = [
            (b, max(0, free["batch/" + i]))
            for i, b in s.batches.items()
            if not b.unavailable and b.sku == k
        ]
        if sum(a for b, a in lots) < n:
            r.blockers.append(
                f"Insufficient supply for {k}. Offer a different quantity or variant"
            )
            return r
        if sum(a for b, a in lots if b.ready and b.source) < n:
            unknown = True
    slots = sorted(
        [t for t in s.slots if t.area == order.area and t.pickup >= s.today],
        key=lambda t: t.arrival,
    )
    if unknown:
        r.next_step = "verify_workshop"
        r.blockers.append("Verify incoming batch readiness with workshop")
        return r

    # Goods that must stay together can wait for the second trip as a group.
    groups = list(
        dict.fromkeys(
            tuple(t.lines) for t in c.conditions if t.lines and t.kind in ("single", "after")
        )
    )[:4]
    special = {i for t in c.conditions for i in t.lines}
    first = sorted(keys, key=lambda i: i not in special)

    def allocate(trips, waiting=frozenset()):
        remaining = {x.id: x.quantity for x in order.lines}
        held = Counter()
        drops = []
        for t in trips:
            items = Counter()
            for i in first:
                k = keys[i]
                if i in waiting and t is not trips[-1]:
                    continue
                pools = ["stock/" + k] + [
                    "batch/" + j
                    for j, b in s.batches.items()
                    if not b.unavailable
                    and b.sku == k
                    and b.ready
                    and b.source
                    and b.ready <= t.pickup
                ]
                for pool in pools:
                    amount = min(remaining[i], max(0, free[pool] - held[pool]))
                    if amount:
                        held[pool] += amount
                        items[i] += amount
                        remaining[i] -= amount
            if not items:
                return
            drops.append(Drop(day=t.arrival, items=items))
        if any(remaining.values()):
            return
        shipping = (
            s.shipping[order.area] * {"none": len(drops), "extra": 1, "all": 0}[c.grant]
        )
        plan = Plan(
            drops=drops,
            holds=held,
            prices=prices,
            goods=goods,
            shipping=shipping,
            discount=discount,
            total=goods + shipping - discount,
        )
        if plan not in r.options:
            r.options.append(plan)

    for slot in slots:
        allocate([slot])
    if not (c.po and c.po.single):
        for a, b in combinations(slots, 2):
            if a.arrival < b.arrival:
                for n in range(len(groups) + 1):
                    for later in combinations(groups, n):
                        allocate([a, b], frozenset(i for g in later for i in g))
    if not r.options:
        r.next_step = "verify_courier"
        r.blockers.append("Verify courier arrival after stock is ready")
        return r
    r.options.sort(
        key=lambda p: (
            len(violations(c, p)),
            p.drops[-1].day,
            len(p.drops),
            -sum(p.drops[0].items.values()),
        )
    )
    unmet = violations(c, r.options[0])
    if "other" in unmet:
        r.next_step = "check_requirement"
    elif set(unmet) & {"free_shipping", "no_extra_fee"}:
        r.next_step = "review_fee_grant"
    elif unmet:
        r.next_step = "offer_alternative"
    else:
        r.next_step = "send_recap"
    return r
