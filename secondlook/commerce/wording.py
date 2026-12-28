"""Bilingual customer wording rendered from checked records. No model writes these sentences."""

from collections import Counter
from datetime import date
from typing import Literal

from .models import Model, Order, Shop

COLORS = {
    "black": "đen",
    "white": "trắng",
    "beige": "be",
    "navy": "xanh navy",
    "red": "đỏ",
    "grey": "xám",
    "gray": "xám",
    "pink": "hồng",
    "yellow": "vàng",
    "brown": "nâu",
    "green": "xanh lá",
    "blue": "xanh dương",
    "purple": "tím",
    "orange": "cam",
    "cream": "kem",
    "floral": "hoa",
}
DAYS_VI = ["thứ Hai", "thứ Ba", "thứ Tư", "thứ Năm", "thứ Sáu", "thứ Bảy", "Chủ nhật"]
DAYS_EN = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
AREAS = {"city": ("nội thành", "in the city"), "province": ("tỉnh", "outside the city")}


class Voice(Model):
    """How the two sides already address each other. Never guessed from a name."""

    customer: Literal["anh", "chị", "bạn", "em", "cô", "chú", "bác", "dì"] = "bạn"
    shop: Literal["em", "shop", "mình", "chị", "anh", "con", "cháu"] = "shop"
    language: Literal["vi", "en"] = "vi"

    @property
    def yes(self):
        return "Dạ " if self.shop in ("em", "shop", "con", "cháu") else ""

    @property
    def soft(self):
        return " ạ" if self.shop in ("em", "shop", "con", "cháu") else " nhé"


def vnd(n):
    return f"{n:,}".replace(",", ".") + "đ", f"{n:,}đ"


def day(d: date):
    return (
        f"{DAYS_VI[d.weekday()]} {d.day}/{d.month}",
        f"{DAYS_EN[d.weekday()]} {d.day} {MONTHS[d.month - 1]}",
    )


def color(key):
    if not key:
        return "", ""
    return COLORS.get(key, key), key


def plural(name, n):
    return name if n == 1 or name.endswith("s") else name + "s"


def item(shop: Shop, line, n=None, size=True, name=True):
    """'7 bộ thun cotton đen size L' and '7 black cotton sets, size L'."""
    n = line.quantity if n is None else n
    p = shop.products.get(line.product or "")
    vi_color, en_color = color(line.color)
    unit = line.unit or (p.unit if p else "")
    # A product name such as "Bộ thun" already starts with its counting word.
    vi_name = p.name.lower() if p and name else unit
    en_name = (p.name_en or p.name).lower() if p and name else "set" if unit == "bộ" else "piece"
    vi = " ".join(x for x in (str(n), vi_name, vi_color) if x)
    en = " ".join(x for x in (str(n), en_color, plural(en_name, n)) if x)
    if size and line.size:
        vi, en = f"{vi} size {line.size}", f"{en}, size {line.size}"
    return vi, en


def joined(parts, last=(" và ", " and ")):
    vi, en = [x for x, _ in parts], [x for _, x in parts]
    if len(parts) < 2:
        return ("".join(vi), "".join(en))
    return ", ".join(vi[:-1]) + last[0] + vi[-1], ", ".join(en[:-1]) + last[1] + en[-1]


def lines(shop: Shop, order: Order, name=False):
    """Fold a shared size into one phrase. Name the products when there is more than one."""
    rows = order.lines
    products = {x.product for x in rows}
    name = name or len(products) > 1 or any(x.unit != "bộ" for x in rows)
    sizes = {x.size for x in rows}
    shared = len(sizes) == 1 and None not in sizes and len(rows) > 1
    vi, en = joined([item(shop, x, size=not shared, name=name) for x in rows])
    if shared:
        s = next(iter(sizes))
        vi, en = f"{vi}, đều size {s}", f"{en}, all size {s}"
    return vi, en


def total_units(order: Order):
    units = {x.unit for x in order.lines}
    if len(units) != 1 or len(order.lines) < 2:
        return None
    n, unit = sum(x.quantity for x in order.lines), next(iter(units))
    if not unit:
        return str(n), str(n)
    return f"{n} {unit}", f"{n} " + plural("set" if unit == "bộ" else "piece", n)


def drop(shop, order, d):
    rows = [x for x in order.lines if d.items.get(x.id)]
    n = sum(d.items.values())
    names = len({x.product for x in order.lines}) > 1 or any(
        x.unit != "bộ" for x in rows
    )
    vi, en = joined(
        [item(shop, x, d.items[x.id], size=names, name=names) for x in rows]
    )
    if len(rows) > 1:
        units = total_units(Order(lines=rows))
        if units:
            m = plural("set" if rows[0].unit == "bộ" else "piece", n)
            vi, en = f"{n} {rows[0].unit} ({vi})", f"{n} {m} ({en})"
    dvi, den = day(d.day)
    return f"{vi} {dvi}", f"{en} on {den}"


def deadline(terms):
    for t in reversed(terms):
        if t.kind in ("before", "by"):
            vi, en = day(t.day)
            return (
                t,
                f"trước {vi}" if t.kind == "before" else f"chậm nhất {vi}",
                f"before {en}" if t.kind == "before" else f"by {en}",
            )
    return None


def late(term, d):
    return bool(term) and (d >= term.day if term.kind == "before" else d > term.day)


def offer(shop: Shop, order: Order, plan, terms, scope, voice: Voice):
    """State every quantity, date and, in full scope, every amount the customer is agreeing to."""
    you, me = voice.customer, voice.shop
    You = you[0].upper() + you[1:]
    soft = voice.soft
    limit = deadline(terms)
    trips = [drop(shop, order, d) for d in plan.drops]
    missed = [d for d in plan.drops if limit and late(limit[0], d.day)]
    vi, en = [], []
    if scope == "schedule":
        if len(trips) == 1:
            vi.append(f"{voice.yes}{me} giao được một lần: {trips[0][0]}{soft}.")
            en.append(f"We can deliver in one trip: {trips[0][1]}.")
        else:
            vi.append(f"{voice.yes}{me} giao được {len(trips)} lần: " + "; ".join(t[0] for t in trips) + f"{soft}.")
            en.append(f"We can deliver in {len(trips)} trips: " + "; ".join(t[1] for t in trips) + ".")
        if limit and missed:
            days = joined([day(d.day) for d in missed])
            some = len(missed) < len(plan.drops)
            vi.append(
                f"{'Phần giao' if some else 'Giao'} {days[0]} trễ hơn ngày {you} cần ({limit[1]})."
            )
            en.append(
                f"{'The part on ' if some else ''}{days[1]} is later than you asked for ({limit[2]})."
            )
        for t in terms:
            if t.kind == "other":
                vi.append(f"{me[0].upper() + me[1:]} giữ đúng yêu cầu của {you}: “{t.text}”.")
                en.append(f"We'll keep to what you asked: “{t.text}”.")
        vi.append(
            f"{You} đồng ý lịch này không{soft}? Phí ship và tổng tiền {me} báo {you} sau."
        )
        en.append(
            "Does this schedule work for you? I'll send shipping and the total next."
        )
        return " ".join(vi), " ".join(en)
    # One line per price, so a customer can check the sum.
    vi.append(f"{voice.yes}{me} gửi {you} đơn cuối{soft}:")
    en.append("Here is your final order:")
    for x in order.lines:
        a, b = item(shop, x)
        price = vnd(plan.prices[x.id])
        amount = vnd(plan.prices[x.id] * x.quantity)
        vi.append(f"• {a}: {price[0]} × {x.quantity} = {amount[0]}")
        en.append(f"• {b}: {price[1]} × {x.quantity} = {amount[1]}")
    goods, fee, total = vnd(plan.goods), vnd(plan.shipping), vnd(plan.total)
    area = AREAS.get(order.area, (order.area, order.area))
    vi_sum, en_sum = [f"Tiền hàng {goods[0]}"], [f"Goods {goods[1]}"]
    if plan.discount:
        off = vnd(plan.discount)
        vi_sum.append(f"giảm {off[0]}")
        en_sum.append(f"discount {off[1]}")
    vi_sum.append(f"ship {area[0]} {fee[0]}" if plan.shipping else "miễn phí ship")
    en_sum.append(f"shipping {area[1]} {fee[1]}" if plan.shipping else "free shipping")
    vi.append(", ".join(vi_sum) + f". Tổng {total[0]}.")
    en.append(", ".join(en_sum) + f". Total {total[1]}.")
    vi.append("Giao " + "; ".join(t[0] for t in trips) + ".")
    en.append("Delivery: " + "; ".join(t[1] for t in trips) + ".")
    if limit and missed:
        days = joined([day(d.day) for d in missed])
        vi.append(f"Lưu ý {days[0]} trễ hơn ngày {you} cần ({limit[1]}).")
        en.append(f"Please note {days[1]} is later than you asked for ({limit[2]}).")
    for t in terms:
        if t.kind == "other":
            vi.append(f"{me[0].upper() + me[1:]} giữ đúng yêu cầu của {you}: “{t.text}”.")
            en.append(f"We'll keep to what you asked: “{t.text}”.")
    vi.append(f"{You} đồng ý thì nhắn {me} để chốt đơn nhé.")
    en.append("If you agree to all of this, reply and I'll confirm the order.")
    return "\n".join(vi), "\n".join(en)


def held(plan):
    """Shelf and incoming units kept apart."""
    out = Counter()
    for key, n in plan.holds.items():
        out[key.split("/", 1)[0]] += n
    return out
