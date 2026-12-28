"""Natural shop wording. Every clause is rendered here from checked records.

The model may choose and order clauses. It cannot write one, so it cannot invent a price,
a date or a promise. The same clauses are used without a model when no provider is available.
"""

from ..commerce.fulfillment import review, violations
from ..commerce.wording import (
    AREAS,
    Voice,
    color,
    deadline,
    which,
    joined,
    lines,
    total_units,
    vnd,
)
from ..commerce.wording import (
    day as day_text,
)
from .provider import check
from .writer import PROMPT, Composition

TOPICS = {
    "shipping_fee": ("phí ship", "shipping"),
    "price": ("giá", "the price"),
    "unit_price": ("giá", "the price"),
    "total": ("tổng tiền", "the total"),
    "delivery_date": ("lịch giao", "delivery dates"),
    "stock": ("hàng còn hay hết", "stock"),
    "discount": ("giảm giá", "a discount"),
    "size_advice": ("tư vấn size", "sizing"),
    "material": ("chất vải", "the fabric"),
    "policy": ("quy định của shop", "the shop's policy"),
    "exchange_policy": ("đổi hàng", "exchanges"),
    "refund": ("hoàn tiền", "a refund"),
    "payment": ("thanh toán", "payment"),
    "deposit": ("đặt cọc", "the deposit"),
    "invoice": ("hóa đơn", "the invoice"),
    "order_status": ("đơn trước", "your earlier order"),
    "customization": ("yêu cầu riêng", "your custom request"),
    "complaint": ("phản ánh", "your concern"),
    "support": ("đơn đã nhận", "the order you received"),
}
ASK = {
    "product": ("{You} lấy mẫu nào để {me} ghi đúng{soft}?", "Which item would you like?"),
    "color": ("{You} lấy màu nào{soft}?", "Which colour would you like?"),
    "size": ("{You} lấy size nào{soft}?", "Which size would you like?"),
    "quantity": (
        "{You} cho {me} xin số lượng chính xác nhé?",
        "How many would you like exactly?",
    ),
    "unit": ("{You} tính theo bộ hay theo cái{soft}?", "Is that in sets or single pieces?"),
    "target_line": (
        "{You} muốn đổi món nào trong đơn{soft}?",
        "Which item in the order should I change?",
    ),
    "area": ("{You} nhận hàng ở đâu{soft}?", "Where should we deliver?"),
    "date": ("{You} cần nhận hàng ngày nào{soft}?", "Which day do you need it?"),
    "intent": (
        "{You} nói rõ thêm giúp {me} để {me} làm đúng ý nhé?",
        "Could you tell me a bit more, so I get this right?",
    ),
    "order_ref": (
        "{You} cho {me} xin mã đơn để {me} kiểm tra nhé?",
        "Could you send me the order number so I can check?",
    ),
    "offer": (
        "{You} đồng ý đúng các điều khoản {me} vừa gửi phải không{soft}?",
        "Do you agree to exactly the terms I just sent?",
    ),
    "fault_details": (
        "{You} chụp giúp {me} chỗ bị lỗi để {me} xử lý nhé?",
        "Could you send a photo of the problem?",
    ),
    "payment": (
        "{You} muốn thanh toán cách nào{soft}?",
        "How would you like to pay?",
    ),
    "other": (
        "{You} nói rõ thêm giúp {me} nhé?",
        "Could you give me a little more detail?",
    ),
}
ITEM = {
    "product": ("mẫu", "item"),
    "color": ("màu", "colour"),
    "size": ("size", "size"),
    "quantity": ("số lượng", "quantity"),
}
PRICE_LIST = ("Bảng giá", "Price list")
COURIER = ("Bên giao hàng", "Courier")
SHELF = ("Tồn kho", "Stock count")
POLICY = ("Quy định của shop", "Shop policy")


class Lexicon:
    """Clauses the reply may use now, grouped so that any selection still reads in order."""

    def __init__(self, voice):
        self.v = voice
        self.text, self.rank, self.cites = {}, {}, {}
        self.default, self.asks = [], {}

    def add(self, key, vi, en, rank=1, default=False, cite=None):
        you = self.v.customer
        fill = {
            "you": you,
            "You": you[0].upper() + you[1:],
            "me": self.v.shop,
            "Me": self.v.shop[0].upper() + self.v.shop[1:],
            "soft": self.v.soft,
        }
        # Plain replacement. Customer words may contain braces, so never use str.format here.
        for k, value in fill.items():
            vi = vi.replace("{" + k + "}", value)
        self.text[key] = (vi, en)
        self.rank[key] = rank
        if default and key not in self.default:
            self.default.append(key)
        if cite:
            self.cites[key] = cite

    def ask(self, topic):
        self.add("ask_" + topic, *ASK[topic], rank=3)
        self.asks["ask_" + topic] = [topic]
        return "ask_" + topic

    def ask_all(self, topics):
        """One question for several details of the same item, the way a shop would type it."""
        item = [t for t in topics if t in ITEM]
        if len(item) < 2:
            return self.ask((item or topics)[0])
        vi, en = joined([ITEM[t] for t in item], (" và ", " and "))
        self.add("ask_item", "{You} cho {me} xin " + vi + " nhé?", f"Could you tell me the {en}?", rank=3)
        self.asks["ask_item"] = item
        return "ask_item"


def lexicon(w, c, analysis, voice):
    s = w.shop
    x = Lexicon(voice)
    x.add("check", "{Me} kiểm tra rồi báo {you} liền{soft}.", "Let me check and get right back to you.", 2)
    topics = {q.topic for q in c.questions if q.answered_by is None}
    unsure = bool(c.pending)
    if analysis:
        topics.update(analysis["reading"]["questions"])
        if analysis.get("unclear"):
            x.default.append(x.ask_all(analysis["unclear"]))
        elif unsure and analysis["clarification"].strip():
            x.default.append(x.ask("intent"))
    if unsure:
        if analysis and analysis["reading"]["intent"] == "cancel_request":
            x.add("cancel_ack", "{Me} nhận được yêu cầu hủy đơn rồi, {me} kiểm tra và báo lại {you} ngay{soft}.", "I've got your request to cancel. I'll check and confirm with you shortly.", 0, True)
        if not topics and not x.default:
            x.default.append("check")
        return x, topics, None

    r = review(w, c)
    order = c.order
    said = [i for i, m in enumerate(c.messages) if m.author == "merchant"]
    mine = said[-1] if said else -1
    spoke = bool(c.messages) and c.messages[-1].author == "customer"
    settled = c.confirmed and not c.review
    if c.cancelled:
        x.add("cancelled", "{Me} đã hủy đơn giúp {you} rồi{soft}. Khi nào cần {you} cứ nhắn {me} nhé.", "I've cancelled the order for you. Message me any time.", 0, True)
        return x, topics, r
    if c.cancel_requested:
        x.add("cancel_ack", "{Me} nhận được yêu cầu hủy đơn rồi, {me} kiểm tra và báo lại {you} ngay{soft}.", "I've got your request to cancel. I'll check and confirm with you shortly.", 0, True)
        return x, topics, r
    if c.confirmed and order != c.confirmed.offer.order:
        x.add("change_ack", "Đơn đã chốt rồi nên {me} kiểm tra phần {you} muốn đổi rồi báo lại ngay{soft}.", "The order is already confirmed, so let me check your change and get right back to you.", 0, True)
    if c.support:
        topics.add("support")
        x.add("support", "{Me} xin lỗi {you} vì sự bất tiện này{soft}. {Me} ghi nhận rồi và đang kiểm tra đơn đó.", "I'm sorry about that. I've noted it and I'm checking that order.", 1)
        if not any(q.topic in ("order_status", "order_id") for q in c.questions):
            x.ask("order_ref")

    if order.lines:
        vi, en = lines(s, order)
        units = total_units(order)
        changed = [
            i
            for i, rev in enumerate(c.revisions)
            if rev.source == "customer" and rev.evidence and rev.evidence.message > mine
            and rev.order.lines != (c.revisions[i - 1].order.lines if i else [])
        ]
        fresh = bool(changed) and not c.confirmed
        same = units and changed and changed[0] and sum(
            z.quantity for z in c.revisions[changed[0] - 1].order.lines
        ) == sum(z.quantity for z in order.lines)
        tvi = f", tổng {'vẫn ' if same else ''}{units[0]}" if units else ""
        ten = f", {'still ' if same else ''}{units[1]} in total" if units else ""
        first = not any(rev.evidence and rev.evidence.message < mine for rev in c.revisions)
        if fresh and first:
            x.add("noted", "{You} lấy " + vi + tvi + " đúng không{soft}?", f"So that's {en}{ten}. Is that right?", 0, True)
        elif fresh:
            x.add("changed", "{Me} đổi rồi{soft}: " + vi + tvi + ".", f"Done: {en}{ten}.", 0, True)
        else:
            x.add("order", "Đơn hiện tại là " + vi + tvi + "{soft}.", f"The order is now {en}{ten}.", 0)
    if settled:
        plan = c.confirmed.offer.plan
        days = joined([day_text(d.day) for d in plan.drops])
        a, b = vnd(plan.total)
        x.add(
            "confirmed",
            "{Me} chốt đơn rồi{soft}, tổng " + a + ", giao " + days[0] + ". Cảm ơn {you}!",
            f"Your order is confirmed: {b}, delivery {days[1]}. Thank you!",
            0,
            mine <= c.confirmed.offer.sent,  # nothing said since the terms went out
        )

    # A price or quantity the customer is only exploring. Computed on a copy by the engine.
    last = c.readings[-1] if c.readings else None
    if last and last.evidence.message != len(c.messages) - 1:
        last = None  # already answered
    if last and last.intent == "hypothetical" and spoke and c.simulations:
        from ..commerce.models import Revision

        copy = c.model_copy(deep=True)
        copy.revisions.append(
            Revision(number=w.version, order=c.simulations[-1].order, source="merchant")
        )
        from .assistant import price

        goods = price(w, copy)
        if goods is not None:
            vi, en = lines(s, c.simulations[-1].order)
            a, b = vnd(goods)
            x.add("trial", "Nếu {you} lấy " + vi + " thì tiền hàng là " + a + "{soft}. Đơn hiện tại {me} vẫn giữ nguyên nhé.", f"For {en}, the goods would come to {b}. I've left your current order as it is.", 1, True, (("Giá thử", "What-if price"), (a, b), PRICE_LIST))

    products = [k for k in dict.fromkeys(z.product for z in order.lines) if k in s.products]
    missing = [k for k in ("product", "color", "size") if any(getattr(z, k) is None for z in order.lines)]
    known = {(v.variant.product, v.variant.color, v.variant.size) for v in s.stock.values()}
    unsold = [z for z in order.lines if z.product and z.color and not any(k[:2] == (z.product, z.color) for k in known)]
    if products:
        rows = []
        for k in products:
            p = s.products[k].price
            name = s.products[k].name, (s.products[k].name_en or s.products[k].name)
            unit = s.products[k].unit
            n = sum(z.quantity for z in order.lines if z.product == k)
            now = p.wholesale if n >= p.threshold else p.retail
            tier = ("giá sỉ" if n >= p.threshold else "giá lẻ", "wholesale" if n >= p.threshold else "retail")
            rows.append((
                f"{name[0].lower()} {vnd(now)[0]} một {unit} ({tier[0]}, sỉ từ {p.threshold} {unit} là {vnd(p.wholesale)[0]})" if n < p.threshold else f"{name[0].lower()} {vnd(now)[0]} một {unit} ({tier[0]} từ {p.threshold} {unit})",
                f"{name[1].lower()} {vnd(now)[1]} each ({tier[1]}, {vnd(p.wholesale)[1]} from {p.threshold})" if n < p.threshold else f"{name[1].lower()} {vnd(now)[1]} each ({tier[1]} from {p.threshold})",
            ))
        vi, en = joined(rows)
        x.add("price", "Giá " + vi + "{soft}.", f"The price is {en}.", 1, cite=(("Giá", "Price"), (vi, en), PRICE_LIST))
        x.text["unit_price"], x.rank["unit_price"] = x.text["price"], 1
        x.cites["unit_price"] = x.cites["price"]
    for z in unsold[:1]:
        have = sorted({k[1] for k in known if k[0] == z.product})
        p = s.products.get(z.product)
        if p:
            a, b = color(z.color)
            vi, en = joined([color(k) for k in have])
            x.add("unsold", f"{p.name} không có màu {a}" + "{soft}, bên {me} có " + vi + ". {You} chọn màu nào nhé?", f"We don't have the {(p.name_en or p.name).lower()} in {b}. It comes in {en}. Which would you like?", 1, True)
            for k in ("noted", "changed"):
                if k in x.default:
                    x.default.remove(k)

    limit = deadline(c.conditions)
    fees = {k: vnd(v) for k, v in s.shipping.items()}
    if c.grant == "all":
        x.add("shipping_fee", "Đơn này {me} miễn phí ship cho {you}{soft}.", "Shipping is free on this order.", 1, cite=(("Phí ship", "Shipping"), ("miễn phí", "free"), ("Bạn quyết định", "Your decision")))
    elif order.area in fees:
        a = AREAS.get(order.area, (order.area, order.area))
        fee = fees[order.area]
        x.add("shipping_fee", f"Phí ship {a[0]} là {fee[0]} mỗi chuyến" + "{soft}.", f"Shipping {a[1]} is {fee[1]} per trip.", 1, cite=(("Phí ship", "Shipping"), fee, PRICE_LIST))
        if last and last.area and "shipping_fee" not in topics:
            x.default.append("shipping_fee")
    elif fees:
        vi, en = joined([(f"{AREAS.get(k, (k, k))[0]} {v[0]}", f"{v[1]} {AREAS.get(k, (k, k))[1]}") for k, v in fees.items()], (", ", " and "))
        x.add("shipping_fee", "Phí ship " + vi + " mỗi chuyến{soft}.", f"Shipping is {en}, per trip.", 1, cite=(("Phí ship", "Shipping"), (vi, en), PRICE_LIST))

    ready = [p for p in r.options if not violations(c, p)] if not c.support else []
    if products and not ready and "total" in topics and "trial" not in x.text:
        from .assistant import price as goods_price

        goods = goods_price(w, c)
        if goods is not None:
            a, b = vnd(goods)
            x.add("goods_so_far", f"Tiền hàng hiện tại là {a}, chưa gồm phí ship" + "{soft}.", f"The goods come to {b} so far, before shipping.", 1, True, (("Tiền hàng", "Goods"), (a, b), PRICE_LIST))
    if ready:
        p = ready[0]
        days = joined([day_text(d.day) for d in p.drops])
        x.add("delivery_date", "Theo lịch hiện tại {me} giao được " + days[0] + "{soft}.", f"On the current schedule we can deliver on {days[1]}.", 1, cite=(("Ngày giao", "Delivery"), days, COURIER))
        a, b = vnd(p.total), vnd(p.shipping)
        x.add("total", f"Tạm tính {a[0]}, gồm ship {b[0]}" + "{soft}.", f"The total comes to {a[1]}, including {b[1]} shipping.", 1, cite=(("Tổng", "Total"), a, PRICE_LIST))
    checked = bool(order.lines) and not missing and not unsold
    if checked and not r.shortages and not any("Resolve product" in b for b in r.blockers):
        x.add("stock", "Hàng {you} cần bên {me} đang có sẵn{soft}.", "Everything you asked for is in stock right now.", 1, cite=(("Hàng có sẵn", "On the shelf"), ("đủ cho đơn này", "covers this order"), SHELF))
    if s.merchant.exchange and any(q in topics for q in ("exchange_policy", "policy")):
        m = s.merchant
        x.add("exchange_policy", m.exchange.rstrip(".") + "{soft}.", (m.exchange_en or m.exchange).rstrip(".") + ".", 1, cite=(("Đổi hàng", "Exchanges"), (m.exchange, m.exchange_en or m.exchange), POLICY))

    if spoke and not c.confirmed and not c.support:
        # The address matters once money or dates depend on it. Until then, don't push for it.
        depends = topics & {"shipping_fee", "total", "delivery_date"} or limit
        if missing and not unsold and not x.asks:
            x.default.append(x.ask_all(missing))
        elif order.lines and not order.area and not unsold and depends and not x.asks and "trial" not in x.text:
            x.default.append(x.ask("area"))
    reopened = c.confirmed and c.review and order == c.confirmed.offer.order and not c.support
    if reopened and not r.options:
        x.add("recheck", "Lịch giao bên {me} vừa có thay đổi, {me} xin lỗi {you}{soft}. {Me} kiểm tra lại rồi báo {you} ngay nhé.", "Something changed on our side, and I'm sorry about that. Let me check the delivery again and get right back to you.", 0, True)
    elif spoke and checked and not r.options and not settled and not c.support:
        if limit and "delivery_date" not in x.text:
            x.add("checking", "{Me} đang kiểm tra hàng và lịch giao " + limit[1] + ", có {me} báo {you} liền{soft}.", f"I'm checking stock and delivery {limit[2]} and will tell you as soon as I know.", 2, True)
        elif r.shortages or order.area:
            x.add("checking", "{Me} đang kiểm tra hàng và lịch giao, có {me} báo {you} liền{soft}.", "I'm checking stock and delivery and will tell you as soon as I know.", 2, True)
    # A condition they just set is acknowledged, never accepted or ignored.
    if last and "checking" not in x.text and not reopened:
        dated = [t for t in last.conditions if t.day]
        if dated and "delivery_date" not in topics and not ready:
            t = dated[-1]
            word = {"before": ("trước", "before"), "by": ("chậm nhất", "by"), "after": ("sau", "after")}[t.kind]
            vi, en = (f"{a} {b}" for a, b in zip(word, day_text(t.day)))
            if t.lines:
                name = which(s, order, t.lines)
                vi, en = f"{name[0]} {vi}", f"{en} for {name[1]}"
            x.add("heard_date", "{Me} ghi nhận {you} cần giao " + vi + ", {me} kiểm tra lịch rồi báo {you}{soft}.", f"I've noted you need delivery {en}. I'll check the schedule and let you know.", 2, True)
        apart = [t for t in [*last.conditions, *(last.permission.requirements if last.permission else [])] if t.kind == "single" and t.lines]
        if apart:
            name = which(s, order, [i for t in apart for i in t.lines])
            x.add("heard_together", "{Me} ghi nhận " + name[0] + " phải giao đủ một lần{soft}.", f"Noted: {name[1]} should come in one delivery.", 2, True)
        if any(t.kind == "other" for t in last.conditions):
            x.add("heard_term", "Yêu cầu của {you} {me} ghi nhận rồi, {me} xem có làm được không rồi báo {you} nhé.", "I've noted what you need. Let me check whether we can do it and tell you.", 2, True)
        if any(t.kind in ("free_shipping", "no_extra_fee") for t in last.conditions) and c.grant == "none" and "shipping_fee" not in topics:
            x.add("heard_fee", "Phần phí ship {me} xem lại rồi báo {you} liền{soft}.", "Let me look at the shipping cost and get right back to you.", 2, True)
    return x, topics, r


def compose(call, w, c, analysis, style, previous, voice):
    x, topics, r = lexicon(w, c, analysis, voice)
    mandatory = []
    for t in sorted(topics):
        if t in x.text:
            mandatory.append(t)
        elif t == "delivery_date" and "checking" in x.text or t == "total" and {"goods_so_far", "trial"} & x.text.keys():
            continue  # already answered as far as the records allow, and still open
        else:
            vi, en = TOPICS.get(t, ("câu này", "that"))
            key = "check_" + (t if t in TOPICS else "other")
            x.add(key, f"Phần {vi} " + "{me} kiểm tra rồi báo {you} liền{soft}." if t in TOPICS else "Câu này {me} kiểm tra rồi báo {you} chính xác{soft}.", f"I'll check on {en} and let you know." if t in TOPICS else "Let me check that so I can give you an exact answer.", 2)
            mandatory.append(key)
    # Anything the server puts by default is a duty, not a style choice.
    mandatory += [k for k in x.default if k not in mandatory]
    if not mandatory:
        mandatory = ["order"] if "order" in x.text and not topics else ["check"]
    tone = analysis["tone"] if analysis else "neutral"
    plan = call(
        "writer",
        PROMPT,
        {
            "messages": [
                [m.author, m.text] for m in c.messages[-12:] if m.author != "signed_po"
            ],
            "questions": sorted(topics),
            "clauses": x.text,
            "required": mandatory,
            "style": style,
            "previous": previous,
            "constraints": "checking" if not (r and r.options) else "uncommitted",
            "tone": tone,
            "language": voice.language,
        },
        Composition,
    )
    check(all(k in x.text for k in plan.clauses), "unsupported_claim")
    chosen = [*plan.clauses, *mandatory]
    if style in ("shorten", "more_concise"):
        chosen = mandatory
    keys, asked = [], False
    for k in dict.fromkeys(chosen):
        if k == "unit_price" and "price" in keys or k == "price" and "unit_price" in keys:
            continue
        if k in x.asks:
            if asked:
                continue
            asked = True
        keys.append(k)
    if len(keys) > 1 and "check" in keys:
        keys.remove("check")
    if "checking" in keys:
        keys = [k for k in keys if k not in ("check_delivery_date", "check_stock")]
    keys.sort(key=lambda k: x.rank.get(k, 1))
    you, me = voice.customer, voice.shop
    opening = plan.opening
    if tone == "frustrated":
        opening = "sorry"
    elif opening == "sorry":
        opening = "none"
    elif style == "friendlier":
        opening = "thanks"
    elif style == "professional":
        opening = "ack"
    if opening == "sorry" and "support" in keys:
        opening = "none"  # that clause apologises already
    start = {
        "sorry": (f"{me} xin lỗi {you}, {me} trả lời chậm{voice.soft}.", "I'm sorry for the slow reply."),
        "thanks": (f"{me} cảm ơn {you} đã nhắn{voice.soft}.", "Thanks for your message!"),
        "ack": (f"{me} đã nhận được tin của {you}{voice.soft}.", "I've received your message."),
        "none": ("", ""),
    }[opening]
    end = {
        "patience": (f"Cảm ơn {you} đã chờ{voice.soft}.", "Thank you for your patience."),
        "thanks": ("", ""),
        "none": ("", ""),
    }[plan.closing if style not in ("shorten", "more_concise") else "none"]
    parts = [start, *[x.text[k] for k in keys], end]
    vi = " ".join(a for a, _ in parts if a)
    en = " ".join(b for _, b in parts if b)
    vi = voice.yes + (vi[0].lower() + vi[1:] if voice.yes and vi[:3] != "TP." else vi)
    vi = vi[0].upper() + vi[1:]
    return {
        "language": voice.language,
        "vi": vi,
        "en": en,
        "private_checks": sorted(t for t in topics if t not in x.text and t != "support"),
        "sources": {k: x.text[k] for k in keys},
        "covers": sorted(t for t in topics if t in keys or t == "unit_price" and "price" in keys),
        "asks": [t for k in keys if k in x.asks for t in x.asks[k]],
        "facts": [x.cites[k] for k in keys if k in x.cites],
        "basis": {
            "order_revision": c.revisions[-1].number if c.revisions and not c.pending else None,
            "shop_revision": w.shop.version,
            "question_messages": [
                q.evidence.message for q in c.questions if q.answered_by is None
            ],
            "provisional": bool(c.pending),
        },
        "review_required": True,
    }
