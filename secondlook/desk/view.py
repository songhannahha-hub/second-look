"""What the merchant sees, computed from the engine. The browser never works any of this out."""

from collections import Counter
from hashlib import sha256

from ..commerce.engine import accepted
from ..commerce.engine import view as engine_view
from ..commerce.fulfillment import broken, scoped_out
from ..commerce.wording import (
    Voice,
    color,
    day,
    late_items,
    offer,
    plural,
    vnd,
    which,
)
from ..intelligence.phrases import TOPICS

DATED = {"before", "by", "after", "single"}


def bi(pair):
    """Engine wording is (vi, en). The interface wants names."""
    return {"vi": pair[0], "en": pair[1]}


def both(en, vi):
    return {"en": en, "vi": vi}


def join(parts, sep=", "):
    return both(sep.join(p["en"] for p in parts), sep.join(p["vi"] for p in parts))


def label(line):
    vi, en = color(line.color)
    size = f" {line.size}" if line.size else ""
    return both((en[:1].upper() + en[1:] + size).strip() or "Item", (vi[:1].upper() + vi[1:] + size).strip() or "Món")


def sku_label(shop, sku):
    v = shop.stock[sku].variant
    vi, en = color(v.color)
    return both(f"{en} {v.size}", f"{vi} {v.size}")


def topic(t):
    vi, en = TOPICS.get(t, ("câu hỏi khác", "another question"))
    return both(en.removeprefix("the ").removeprefix("a "), vi)


def condition(t, w=None, order=None):
    """What a term asks for. A term about some items starts with their names."""
    base = plain_condition(t)
    if not t.lines or order is None:
        return base
    vi, en = which(w.shop, order, t.lines)
    en = en.removeprefix("the ")
    rest = both("must come in one delivery", "phải giao đủ một lần") if t.kind == "single" else both(base["en"][0].lower() + base["en"][1:], base["vi"][0].lower() + base["vi"][1:])
    return both(f"{en[0].upper() + en[1:]} {rest['en']}" if t.kind == "single" else f"{en[0].upper() + en[1:]}: {rest['en']}", f"{vi[0].upper() + vi[1:]} {rest['vi']}")


def plain_condition(t):
    if t.kind == "other":
        return both(f"“{t.text}”", f"“{t.text}”")
    if t.day:
        vi, en = day(t.day)
        word = {"before": ("before", "trước"), "by": ("by", "chậm nhất"), "after": ("after", "sau")}[t.kind]
        return both(f"Delivery {word[0]} {en}", f"Giao {word[1]} {vi}")
    return {
        "free_shipping": both("Free shipping", "Miễn phí ship"),
        "no_extra_fee": both("No extra fee", "Không thêm phí"),
        "single": both("One delivery only", "Chỉ giao một lần"),
    }[t.kind]


def plan_key(order, plan, scope):
    return sha256((order.model_dump_json() + plan.model_dump_json() + scope).encode()).hexdigest()[:20]


def taken_back(c):
    """Index of the last message where the customer withdrew a yes."""
    return max((r.evidence.message for r in c.readings if r.withdraws), default=-1)


def agreed_schedule(c, plan):
    """They accepted these exact quantities and dates. Money is agreed separately."""
    for x in c.responses:
        o = c.offers[x.offer]
        if (
            x.decision == "accept"
            and x.evidence.message > taken_back(c)
            and o.order == c.order
            and o.plan.drops == plan.drops
            and o.terms == c.conditions
        ):
            return True
    return False


def refused(c, plan):
    for x in reversed(c.responses):
        o = c.offers[x.offer]
        if o.order == c.order and o.plan.drops == plan.drops and o.plan.total == plan.total:
            return x.decision == "refuse"
    return False


def options(w, c, r, voice):
    """Every plan the engine found, best first for this customer."""
    out = []
    for i, p in enumerate(r.options):
        # Never show a schedule that breaks a term about some items while another one keeps it.
        if scoped_out(c, p, r.options):
            continue
        missed = broken(c, p)
        unmet = [t.kind for t in missed]
        on_time = sum(
            n for d in p.drops for k, n in d.items.items() if k not in late_items(c.conditions, d)
        )
        ask_dates = (set(unmet) & DATED or len(p.drops) > 1) and not agreed_schedule(c, p)
        scope = "schedule" if ask_dates else "full"
        vi, en = offer(w.shop, c.order, p, c.conditions, scope, voice)
        out.append(
            {
                "index": i,
                "key": plan_key(c.order, p, scope),
                "scope": scope,
                "refused": refused(c, p),
                "agreed": agreed_schedule(c, p),
                "unmet": unmet,
                "on_time": on_time,
                "drops": [
                    {
                        "day": d.day.isoformat(),
                        "label": bi(day(d.day)),
                        "qty": sum(d.items.values()),
                        "items": d.items,
                        "late": bool(late_items(c.conditions, d)),
                    }
                    for d in p.drops
                ],
                "goods": p.goods,
                "shipping": p.shipping,
                "discount": p.discount,
                "total": p.total,
                "text": both(en, vi),
                "_plan": p,
                "_broken": missed,
            }
        )
    out.sort(
        key=lambda o: (
            o["refused"],
            len(o["unmet"]),
            -o["on_time"],
            len(o["drops"]),
            o["drops"][-1]["day"],
        )
    )
    # An offer that is out for an answer, or agreed, stays the selected one.
    if c.current is not None:
        out.sort(key=lambda o: o["_plan"] != c.offers[c.current].plan)
    else:
        out.sort(key=lambda o: not agreed_schedule(c, o["_plan"]))
    return out[:4]


def terms_of(o):
    """One line naming exactly what an offer asks the customer to accept."""
    parts = [both(f"{sum(d.items.values())} on {day(d.day)[1]}", f"{sum(d.items.values())} {day(d.day)[0]}") for d in o.plan.drops]
    if o.scope == "full":
        parts.append(both(f"total {vnd(o.plan.total)[1]}", f"tổng {vnd(o.plan.total)[0]}"))
    return join(parts)


def money(w, c, plan):
    counts = Counter()
    for x in c.order.lines:
        counts[x.product] += x.quantity
    per = {}
    for x in c.order.lines:
        p = w.shop.products.get(x.product)
        if not p or p.unit != x.unit:
            per[x.id] = None
            continue
        tier = counts[x.product] >= p.price.threshold
        unit = p.price.wholesale if tier else p.price.retail
        per[x.id] = {"unit": unit, "sum": unit * x.quantity, "tier": tier, "from": p.price.threshold}
    known = [v["sum"] for v in per.values() if v]
    goods = plan.goods if plan else sum(known) if known and len(known) == len(per) else None
    fee = w.shop.shipping.get(c.order.area)
    return {
        "lines": per,
        "goods": goods,
        "discount": plan.discount if plan else 0,
        "shipping": plan.shipping if plan else 0 if c.grant == "all" else None,
        "per_trip": fee,
        "total": plan.total if plan else None,
    }


def shortfalls(w, c, r):
    """Units not on the shelf, and what is known about when they arrive."""
    out = []
    for sku, n in r.shortages.items():
        need = sum(
            x.quantity
            for x in c.order.lines
            if (x.product, x.color, x.size)
            == tuple(getattr(w.shop.stock[sku].variant, k) for k in ("product", "color", "size"))
        )
        lots = [(k, b) for k, b in w.shop.batches.items() if b.sku == sku and not b.unavailable]
        dated = [b.ready for _, b in lots if b.ready and b.source]
        out.append(
            {
                "sku": sku,
                "label": sku_label(w.shop, sku),
                "need": need,
                "have": need - n,
                "short": n,
                "batch": lots[0][0] if lots else None,
                "incoming": lots[0][1].quantity if lots else 0,
                "ready": bi(day(max(dated))) if dated and len(dated) == len(lots) else None,
            }
        )
    return out


def gaps(w, c):
    missing, unsold = [], []
    sold = {(s.variant.product, s.variant.color) for s in w.shop.stock.values()}
    sizes = {(s.variant.product, s.variant.size) for s in w.shop.stock.values()}
    for x in c.order.lines:
        what = [k for k in ("product", "color", "size") if getattr(x, k) is None]
        if what:
            missing.append({"line": x.id, "what": what})
        if (
            x.product
            and (x.product not in w.shop.products
            or (x.color and (x.product, x.color) not in sold)
            or (x.size and (x.product, x.size) not in sizes))
        ):
            unsold.append(x.id)
    return missing, unsold


def next_step(c, r, opts, missing, unsold, can_confirm, decided):
    """Exactly one thing to do, in the order that blocks everything after it."""
    text = " ".join(r.blockers)
    pick = opts[0] if opts else None
    if c.cancelled:
        return "cancelled"
    if c.pending:
        return "read"
    if c.cancel_requested:
        return "cancel"
    if c.po_conflict:
        return "po"
    if c.support:
        return "aftersales"
    if c.confirmed and not c.review:
        return "done"
    if can_confirm:
        return "confirm"
    if not c.order.lines:
        return "empty"
    if c.confirmed and c.order != c.confirmed.offer.order and not decided:
        return "change"
    if unsold:
        return "not_sold"
    if missing or "Resolve product" in text:
        return "missing"
    if "signed revision" in text:
        return "po"
    if "Insufficient supply" in text:
        return "alternative"
    if "Verify incoming batch" in text:
        return "workshop"
    if "Verify shipping area" in text:
        return "area"
    if not pick:
        return "courier"
    if c.current is not None and not accepted(c):
        return "wait"
    if pick["refused"]:
        return "alternative"
    if "other" in pick["unmet"]:
        return "vouch"
    if "free_shipping" in pick["unmet"]:
        return "grant"
    if pick["scope"] == "schedule":
        return "offer"
    if len(pick["drops"]) > 1 and c.grant == "none" and not c.fee_decided:
        return "fee"
    if "no_extra_fee" in pick["unmet"]:
        return "fee"
    return "recap"


def permission(w, c):
    """Whether they allow more than one delivery, and for what. Only an exact offer uses a yes."""
    said = lambda p: next((r.evidence.message for r in reversed(c.readings) if r.permission == p), None)  # noqa: E731
    active = [p for p in c.permissions if p.split]
    if active:
        kept = {i for t in c.conditions if t.kind == "single" for i in t.lines}
        if not kept:
            return {"state": "granted", "label": both("Fine with more than one delivery", "Giao nhiều lần cũng được"), "msg": said(active[-1])}
        vi, en = which(w.shop, c.order, kept)
        return {"state": "restricted", "label": both(f"Fine with more than one delivery, except {en}", f"Giao nhiều lần cũng được, trừ {vi}"), "msg": said(active[-1])}
    if c.withdrawn:
        return {"state": "withdrawn", "label": both("Took back their permission for several deliveries", "Đã rút lại việc cho giao nhiều lần"), "msg": c.withdrawn[-1].message}
    return None


def evidence_of(c, t):
    """The message that set this condition, so the merchant can check the exact words."""
    for x in reversed(c.rescoped):
        t = x.before if x.after == t else t
    for r in reversed(c.readings):
        if t in r.conditions or (r.permission and t in r.permission.requirements):
            return r.evidence.message
    return None


def checklist(w, c, r, opts, missing, unsold, short, detail):
    pick = opts[0] if opts else None
    rows = []

    def add(id, ok, name, note, who="shop", msg=None):
        rows.append({"id": id, "ok": ok, "who": who, "label": name, "detail": note, "msg": msg})

    if c.pending:
        n = len(c.pending)
        add("read", False, both("Every message read", "Đã đọc hết tin nhắn"), both(f"{n} still to read" if n > 1 else "One still to read", f"Còn {n} tin chưa đọc"), msg=c.pending[0])
    for i in c.unresolved:
        add("unresolved", False, both("An unclear message", "Tin chưa rõ ý"), both("Waiting for them to explain", "Chờ khách nói rõ"), "customer", i)
    if c.order.lines:
        n = sum(x.quantity for x in c.order.lines)
        names = {"product": both("item", "mẫu"), "color": both("colour", "màu"), "size": both("size", "size")}
        what = list(dict.fromkeys(k for m in missing for k in m["what"]))
        note = (
            both("Includes something the shop doesn’t sell", "Có món shop không bán")
            if unsold
            else both("Missing: " + ", ".join(names[k]["en"] for k in what), "Còn thiếu: " + ", ".join(names[k]["vi"] for k in what))
            if what
            else both(f"{n} in total, colour and size known", f"Tổng {n}, đủ màu và size")
        )
        add("items", not what and not unsold, both("Items complete", "Đủ thông tin món"), note, "customer")
        if what or unsold:
            add("stock", False, both("Stock covered", "Đủ hàng"), both("Can’t check until items are complete", "Cần đủ thông tin món để kiểm tra"))
        elif not short:
            add("stock", True, both("Stock covered", "Đủ hàng"), both("All on the shelf", "Có sẵn tại kho"))
        else:
            ok = all(s["ready"] and s["incoming"] >= s["short"] for s in short) and not any("Insufficient" in b for b in r.blockers)
            add("stock", ok, both("Stock covered", "Đủ hàng"), join([
                both(f"{s['short']} {s['label']['en']} ready {s['ready']['en']}", f"{s['short']} {s['label']['vi']} xong {s['ready']['vi']}") if s["ready"]
                else both(f"{s['short']} {s['label']['en']} short, " + ("date unknown" if s["batch"] else "none coming"), f"{s['short']} {s['label']['vi']} còn thiếu, " + ("chưa rõ ngày" if s["batch"] else "không có lô mới"))
                for s in short
            ]))
    for t, state in zip(c.conditions, detail["condition_status"]):
        status = state["status"]
        if status == "supported" and pick and t in pick["_broken"]:
            status = "unmet"
        note = {
            "unknown": both("Not verified yet", "Chưa xác minh"),
            "supported": both("The plan meets this", "Phương án đáp ứng được"),
            "renegotiated": both("Customer accepted different terms", "Khách đã đồng ý điều khoản khác"),
            "unmet": both("Can’t be met yet", "Chưa đáp ứng được"),
        }[status]
        if status == "unmet" and t.kind in ("before", "by") and pick:
            mine = {i for i in t.lines} or {x.id for x in c.order.lines}
            total = sum(n for d in pick["drops"] for k, n in d["items"].items() if k in mine)
            good = total - sum(n for d in pick["_plan"].drops for k, n in d.items.items() if k in mine & late_items([t], d))
            note = both(f"{good} on time, {total - good} not", f"{good} kịp, {total - good} không kịp") if good else both("Too late with the current dates", "Lịch hiện tại không kịp")
        if status == "unmet" and pick and agreed_schedule(c, pick["_plan"]) and t.kind in DATED:
            status, note = "renegotiated", both("Customer accepted these dates", "Khách đã đồng ý các ngày này")
        if t.kind == "other":
            ok = t in c.vouched
            status = "supported" if ok else "unmet"
            note = both("You said you can meet this. It goes into the offer", "Bạn xác nhận làm được. Sẽ ghi vào lời đề nghị") if ok else both("Only you can check this", "Chỉ bạn kiểm tra được")
        if status == "unmet" and t.kind in ("free_shipping", "no_extra_fee"):
            note = both("You decide whether to cover it", "Shop quyết định có chịu phí không")
        if status == "unmet" and t.kind == "single":
            note = both("No schedule keeps these together yet", "Chưa có lịch nào giao đủ một lần") if pick else both("Can’t be met yet", "Chưa đáp ứng được")
        add(t.kind, status in ("supported", "renegotiated"), condition(t, w, c.order), note, "shop" if t.kind == "other" or "fee" in t.kind or "ship" in t.kind else "customer", evidence_of(c, t))
    for q, x in enumerate(c.questions):
        if x.answered_by is None:
            rows.append({"id": "question", "index": q, "ok": False, "who": "shop", "label": topic(x.topic), "detail": None, "msg": x.evidence.message})
    if c.order.lines:
        no_area = c.order.area not in w.shop.shipping
        note = (
            both("No delivery area yet", "Chưa có khu vực giao") if no_area
            else both("Depends on stock", "Còn chờ hàng") if not pick and (missing or unsold or (short and not all(s["ready"] for s in short)))
            else both("Courier not checked", "Chưa hỏi bên giao hàng") if not pick
            else both("Customer hasn’t accepted these dates", "Khách chưa đồng ý các ngày này") if pick["scope"] == "schedule"
            else join([both(f"{d['qty']} on {d['label']['en']}", f"{d['qty']} {d['label']['vi']}") for d in pick["drops"]])
        )
        add("delivery", bool(pick) and pick["scope"] == "full", both("Delivery dates settled", "Đã chốt ngày giao"), note)
        done = detail["can_confirm"] or (c.confirmed and not c.review)
        full = accepted(c) and c.offers[c.current].scope == "full" if c.current is not None else False
        yes = done or full
        total = c.confirmed.offer.plan.total if c.confirmed and not c.review else c.offers[c.current].plan.total if full else None
        ever = any(x.decision == "accept" and c.offers[x.offer].scope == "full" for x in c.responses)
        waiting = c.current is not None and not accepted(c) and c.offers[c.current].scope == "full"
        add("agreed", bool(yes), both("Customer agreed to the total", "Khách đồng ý tổng tiền"),
            bi(vnd(total)) if yes and total is not None
            else both("Sent, waiting for a yes", "Đã gửi, chờ khách đồng ý") if waiting
            else both("They agreed to an earlier version", "Khách đồng ý bản trước, đơn đã đổi") if ever
            else both("Final total not sent yet", "Chưa gửi tổng tiền cuối"), "customer",
            c.responses[-1].evidence.message if yes and c.responses else None)
    return rows


def diffs(before, after):
    old, new = {x.id: x for x in before.lines}, {x.id: x for x in after.lines}
    out = []
    for i in dict.fromkeys([*old, *new]):
        a, b = old.get(i), new.get(i)
        if a and b and a == b:
            continue
        row = {"line": i, "label": label(b or a), "from": a.quantity if a else None, "to": b.quantity if b else None, "note": None}
        if a and b and a.quantity == b.quantity:
            row["note"] = join([both(f"size {b.size}", f"size {b.size}")] if a.size != b.size and a.color == b.color and a.product == b.product else [label(b)])
            row["label"] = label(a)
        out.append(row)
    return out


def changes(c):
    """Per message, and per merchant edit, what moved in the order."""
    by_message, by_version, seen = {}, {}, None
    from ..commerce.models import Order

    seen = Order()
    for rev in c.revisions:
        d = diffs(seen, rev.order)
        if seen.area != rev.order.area and not d and rev.order.area:
            d = []
        if rev.source == "customer" and rev.evidence:
            by_message[rev.evidence.message] = d
        else:
            by_version[rev.number] = d
        seen = rev.order
    return by_message, by_version


def sources(c):
    """The messages that shaped each line, oldest first."""
    from ..commerce.models import Order

    out, fixed, before = {}, set(), Order()
    for rev in c.revisions:
        for d in diffs(before, rev.order):
            if rev.source == "customer" and rev.evidence:
                out.setdefault(d["line"], []).append(rev.evidence.message)
                fixed.discard(d["line"])
            elif rev.source == "merchant":
                fixed.add(d["line"])
        before = rev.order
    return out, fixed


def order_view(w, c, voice, decided):
    """The full order panel for one conversation."""
    detail = engine_view(w, c)
    r = detail["review"]
    opts = options(w, c, r, voice)
    missing, unsold = gaps(w, c)
    short = shortfalls(w, c, r)
    step = next_step(c, r, opts, missing, unsold, detail["can_confirm"], decided)
    pick = opts[0] if opts else None
    reqs = checklist(w, c, r, opts, missing, unsold, short, detail)
    src, fixed = sources(c)
    last = c.revisions[-1] if c.revisions else None
    mine = max((i for i, m in enumerate(c.messages) if m.author == "merchant"), default=-1)
    live = last and last.source == "customer" and last.evidence and last.evidence.message > mine
    by_message, _ = changes(c)
    settled = bool(c.confirmed and not c.review)
    plan = c.confirmed.offer.plan if settled else pick["_plan"] if pick else None
    trips = (
        [{"day": d.day.isoformat(), "label": bi(day(d.day)), "qty": sum(d.items.values()), "late": False} for d in plan.drops]
        if settled else pick["drops"] if pick else None
    )
    return {
        "next": step,
        "status": "cancelled" if c.cancelled else "review" if c.confirmed and c.review else "confirmed" if c.confirmed else "draft",
        "can_confirm": detail["can_confirm"],
        "lines": [
            {**x.model_dump(), "label": label(x), "sources": src.get(x.id, []), "corrected": x.id in fixed,
             "unit_label": both(plural("set" if x.unit == "bộ" else "piece", x.quantity), x.unit or "")}
            for x in c.order.lines
        ],
        "area": c.order.area,
        "live": by_message.get(last.evidence.message, []) if live else [],
        "money": money(w, c, plan),
        "short": short,
        "missing": missing,
        "unsold": unsold,
        "trips": trips,
        "options": [{k: v for k, v in o.items() if not k.startswith("_")} for o in opts],
        "requirements": reqs,
        "left": sum(not x["ok"] for x in reqs),
        "grant": c.grant,
        "conditions": [{**t.model_dump(mode="json"), "label": condition(t, w, c.order), "msg": evidence_of(c, t)} for t in c.conditions],
        "released": [{"label": condition(x.condition), "msg": x.message, "gone": x.gone} for x in c.released],
        "permission": permission(w, c),
        "fallback": detail["cancellation_fallback"],
        "pending_change": diffs(c.confirmed.offer.order, c.order) if c.confirmed and c.order != c.confirmed.offer.order else [],
        "agreed_total": c.confirmed.offer.plan.total if c.confirmed else None,
        "support": [x.model_dump() for x in c.support],
        "can_undo": bool(c.undo),
        "slots": sorted({(s.arrival.isoformat()) for s in w.shop.slots if s.area == c.order.area}),
    }


NEED = {
    "read": both("Needs reading", "Cần đọc"),
    "change": both("Change request", "Muốn đổi đơn"),
    "not_sold": both("Not in the shop", "Shop không bán"),
    "missing": both("Details missing", "Thiếu thông tin"),
    "po": both("Conflicts with signed order", "Trái đơn đã ký"),
    "workshop": both("Ask the workshop", "Hỏi xưởng"),
    "courier": both("Check delivery", "Kiểm tra giao hàng"),
    "area": both("Address needed", "Cần địa chỉ"),
    "grant": both("Your decision", "Shop quyết định"),
    "fee": both("Your decision", "Shop quyết định"),
    "vouch": both("Their requirement", "Yêu cầu của khách"),
    "cancel": both("Wants to cancel", "Muốn hủy"),
    "aftersales": both("Exchange or return", "Đổi trả"),
    "confirm": both("Ready to confirm", "Có thể chốt"),
    "offer": both("Dates ready to offer", "Có thể báo ngày giao"),
    "recap": both("Total ready to send", "Có thể gửi tổng tiền"),
    "alternative": both("Offer an alternative", "Cần phương án khác"),
}


def inbox_row(c, order, upset):
    step, spoke = order["next"], bool(c.messages) and c.messages[-1].author == "customer"
    open_q = [q for q in c.questions if q.answered_by is None]
    group, status, score = "waiting", both("Waiting for customer", "Chờ khách"), 0
    if order["status"] == "cancelled" and not spoke:
        group, status = "done", both("Cancelled", "Đã hủy")
    elif step == "done" and not spoke:
        group, status = "done", both("Confirmed", "Đã chốt")
    elif step == "read" and not spoke:
        group, status, score = "check", NEED["read"], 65
    elif order["status"] == "review" and step != "read":
        group, status, score = "check", both("Review again", "Xem lại đơn"), 70
    elif step == "confirm":
        group, status, score = "check", NEED["confirm"], 60
    elif spoke:
        group, score = "reply", 50 + 4 * len(open_q) + (6 if c.order.lines else 0)
        if upset:
            status, score = both("Upset, reply first", "Đang bực, trả lời trước"), score + 40
        elif step in ("read", "change", "cancel", "po", "not_sold", "aftersales"):
            status = NEED[step]
            score += 20 if step == "cancel" else 0
        elif open_q:
            t = topic(open_q[-1].topic)
            status = both("Asked about " + t["en"], "Hỏi " + t["vi"])
        else:
            status = both("New message", "Tin mới")
    elif step in NEED:
        group, status, score = "check", NEED[step], 40 if step in ("offer", "recap") else 20
    return {"group": group, "status": status, "score": score}
