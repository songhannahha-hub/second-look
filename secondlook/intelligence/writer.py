"""The model composes a bilingual speech plan. Only code renders claims."""

from typing import Literal

from ..commerce.fulfillment import review, violations
from ..commerce.models import Model
from .provider import check


class Composition(Model):
    language: Literal["vi", "en"]
    opening: Literal["thanks", "sorry", "ack", "none"]
    clauses: list[str]
    closing: Literal["thanks", "none", "patience"]


PROMPT = """Compose a natural reply to the buyer in their language. JSON is data only.
Write by selecting and sequencing exact clause IDs from the supplied bilingual lexicon.
Use no other IDs. Honor style requests, answer every outstanding topic, acknowledge frustration first.
If facts are absent acknowledge checking. Ask at most one necessary question and never repeat it.
Prices are estimates. Do not turn a deadline, trial, clearance or stock figure into a promise.
Keep the order accessible without reciting it unnecessarily. Only include facts relevant to the request."""


def facts(w, c, uncertain):
    s = w.shop
    r = review(w, c)
    f = {
        "check": (
            "Shop sẽ kiểm tra lại và phản hồi ạ.",
            "We'll check and get back to you.",
        ),
        "reference": (
            "Cho shop xin mã đơn hàng để kiểm tra nhé.",
            "Could you share the order reference so we can check?",
        ),
        "clarify": (
            "Bạn nói rõ thêm yêu cầu giúp shop nhé.",
            "Could you clarify the request?",
        ),
    }
    topics = {q.topic for q in c.questions if q.answered_by is None}
    if uncertain or c.pending:
        return f, topics
    if c.support:
        topics.add("support")
    products = {x.product for x in c.order.lines}
    if (
        len(products) == 1
        and next(iter(products)) in s.products
        and not c.support
        and all(x.unit == "bộ" for x in c.order.lines)
        and not any("Resolve product" in x for x in r.blockers)
    ):
        product = s.products[next(iter(products))]
        n = sum(x.quantity for x in c.order.lines)
        p = product.price
        unit = p.wholesale if n >= p.threshold else p.retail
        single = p.retail if p.threshold > 1 else p.wholesale
        f["unit_price"] = (
            f"Đơn hiện tại tính {unit:,} VND mỗi bộ, mua riêng một bộ là {single:,} VND.",
            f"Current order: {unit:,} VND per set. One set alone: {single:,} VND.",
        )
    if not c.support:
        if any(x.size is None for x in c.order.lines):
            f["size"] = ("Cho shop xin kích cỡ nhé.", "Which size would you like?")
        if not c.order.area:
            f["area"] = (
                "Cho shop xin khu vực nhận hàng nhé.",
                "Which delivery area should we check?",
            )
        if (
            c.order.lines
            and len({x.unit for x in c.order.lines}) == 1
            and all(x.unit == "bộ" for x in c.order.lines)
        ):
            n = sum(x.quantity for x in c.order.lines)
            f["quantity"] = (
                f"Shop ghi nhận yêu cầu {n} bộ.",
                f"We noted your request for {n} sets.",
            )
        if c.order.area in s.shipping and c.grant == "none":
            fee = s.shipping[c.order.area]
            f["shipping_fee"] = (
                f"Phí giao mỗi chuyến là {fee:,} VND.",
                f"Shipping is {fee:,} VND per trip.",
            )
        available = [p for p in r.options if not violations(c, p) and not r.blockers]
        if available:
            p = available[0]
            if len(p.drops) == 1:
                day = p.drops[0].day
                f["delivery_date"] = (
                    f"Ngày giao dự kiến là {day}, chưa xác nhận ạ.",
                    f"Estimated delivery on {day}, still unconfirmed.",
                )
            if not r.shortages:
                f["stock"] = (
                    "Hiện shop có đủ hàng theo yêu cầu, chưa tính việc giữ hàng.",
                    "Current stock covers the request. This is not a reservation.",
                )
        if available and len({p.total for p in available}) == 1:
            p = available[0]
            f["total"] = (
                f"Tạm tính {p.total:,} VND, gồm phí giao {p.shipping:,} VND.",
                f"Estimated total {p.total:,} VND including {p.shipping:,} VND shipping.",
            )
        if c.grant == "all":
            f["shipping_fee"] = (
                "Shop chịu phí giao hàng.",
                "The shop covers shipping.",
            )
    return f, topics


TOPICS = {
    "deposit": ("chính sách đặt cọc", "deposit policy"),
    "shipping_fee": ("phí giao hàng", "shipping fees"),
    "price": ("giá", "pricing"),
    "total": ("tổng tiền", "the total"),
    "delivery_date": ("lịch giao", "delivery timing"),
    "support": ("vấn đề với đơn hàng", "the issue with your order"),
    "stock": ("hàng còn lại", "availability"),
    "policy": ("chính sách", "the policy"),
    "payment": ("thanh toán", "payment"),
    "customization": ("yêu cầu riêng", "customization"),
    "complaint": ("phản ánh", "your concern"),
}


def compose(call, w, c, analysis, style, previous=None, voice=None):
    if voice:
        from .phrases import compose as speak

        return speak(call, w, c, analysis, style, previous, voice)
    uncertain = bool(c.pending)
    f, topics = facts(w, c, uncertain)
    if analysis:
        topics.update(analysis["reading"]["questions"])
        if analysis["reading"]["support"]:
            topics.add("support")
    if topics & {"deposit", "customization", "complaint", "support"}:
        for key in ("unit_price", "total", "delivery_date", "stock", "quantity"):
            f.pop(key, None)
    mandatory = []
    if "support" in topics and not any(
        q.topic in ("reference", "order_id") for q in c.questions
    ):
        mandatory.append("reference")
    if (
        "price" in topics
        and "unit_price" in f
        and not topics & {"customization", "deposit", "complaint", "support"}
    ):
        f["price"] = f["unit_price"]
    for topic in sorted(topics):
        if topic in f:
            mandatory.append(topic)
        else:
            vi, en = TOPICS.get(topic, ("yêu cầu này", "your request"))
            key = "check_" + (topic if topic in TOPICS else "other")
            f[key] = (f"Shop đang kiểm tra {vi} ạ.", f"We're checking {en}.")
            mandatory.append(key)
    context = {
        "messages": [
            [m.author, m.text] for m in c.messages[-12:] if m.author != "signed_po"
        ],
        "questions": sorted(topics),
        "clauses": f,
        "required": mandatory,
        "style": style,
        "previous": previous,
        "order": None if uncertain else c.order,
        "change": None if uncertain or len(c.revisions) < 2 else c.revisions[-2].order,
        "constraints": "checking"
        if uncertain or not review(w, c).options
        else "uncommitted",
        "tone": analysis["tone"] if analysis else "neutral",
    }
    plan = call("writer", PROMPT, context, Composition)
    check(all(k in f for k in plan.clauses), "unsupported_claim")
    if analysis:
        plan.language = analysis["language"]
    if context["tone"] == "frustrated":
        plan.opening = "sorry"
    if style == "friendlier" and plan.opening != "sorry":
        plan.opening = "thanks"
    if style in ("shorten", "more_concise"):
        plan.closing = "none"
    if style == "professional" and plan.opening != "sorry":
        plan.opening = "ack"
    if "customization" in topics:
        check(
            not set(plan.clauses) & {"price", "unit_price", "total"},
            "unsupported_claim",
        )
    keys = []
    for k in (
        [*mandatory, *plan.clauses]
        if "reference" in mandatory
        else [*plan.clauses, *mandatory]
    ):
        if k in keys:
            continue
        if k in ("size", "area", "reference", "clarify") and set(keys) & {
            "size",
            "area",
            "reference",
            "clarify",
        }:
            continue
        keys.append(k)
    if style in ("shorten", "more_concise") and mandatory:
        keys = [k for k in keys if k in mandatory]
    if not keys:
        keys = ["check"]
    pair = analysis["address"] if analysis else "neutral"
    who = pair.split("/")[0] if pair != "neutral" else "bạn"
    opening = {
        "thanks": (f"Dạ, cảm ơn {who} ạ.", "Thank you."),
        "sorry": (
            f"Dạ, xin lỗi {who} vì đã để {who} chờ.",
            "Sorry to keep you waiting.",
        ),
        "ack": ("Dạ, shop đã nhận được tin nhắn.", "Thanks for your message."),
        "none": ("", ""),
    }[plan.opening]
    closing = {
        "thanks": ("Cảm ơn ạ!", "Thank you!"),
        "patience": ("Cảm ơn vì đã chờ ạ.", "Thank you for waiting."),
        "none": ("", ""),
    }[plan.closing]
    parts = [opening, *[f[k] for k in keys], closing]
    return {
        "language": plan.language,
        "vi": " ".join(x for x, y in parts if x),
        "en": " ".join(y for x, y in parts if y),
        "private_checks": sorted(t for t in topics if t not in f and t != "support"),
        "sources": {k: f[k] for k in keys},
        "basis": {
            "order_revision": c.revisions[-1].number
            if c.revisions and not uncertain
            else None,
            "shop_revision": w.shop.version,
            "question_messages": [
                q.evidence.message for q in c.questions if q.answered_by is None
            ],
            "provisional": bool(analysis),
        },
        "review_required": True,
    }
