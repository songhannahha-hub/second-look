"""Which items a delivery term covers, and a deterministic check for terms a model flattened.

A customer often allows one thing for one product and refuses it for another. The planner needs to
know which lines a term covers, so a term names order lines. A term without lines covers the order.
"""

import re
import unicodedata

from .changes import Blocked, apply
from .models import Condition

SCOPED = ("single", "before", "by", "after")


def fold(text):
    return "".join(
        ch
        for ch in unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
        if not unicodedata.combining(ch)
    )


def flat(text):
    """Folded text with exactly one character per original character, so offsets carry over."""
    return "".join((fold(ch) or " ")[0] for ch in unicodedata.normalize("NFC", text))


def covers(term, day_items):
    """The part of one delivery that a term is about."""
    return set(day_items) & set(term.lines) if term.lines else set(day_items)


def follow(term, operations, order, customer=True):
    """Keep a term attached to its goods when units move to another line.

    Returns the term to keep, or None when the customer removed everything it was about. If the
    merchant removed it, the term widens to the whole order, because a correction made by the shop
    must never quietly drop what the customer asked for.
    """
    if not term.lines:
        return term
    ids = list(term.lines)
    for op in operations:
        if op.kind == "move" and op.ids[0] in ids and op.target not in ids:
            ids.append(op.target)
    now = {x.id for x in order.lines}
    ids = [i for i in ids if i in now]
    if ids == term.lines:
        return term
    if not ids and customer:
        return None
    return term.model_copy(update={"lines": ids})


# ---- reading limits on deliveries straight from the words

ONE = r"(1|mot)"
TRIP = r"(lan|chuyen|dot)"
TOGETHER = re.compile(
    rf"\b(du (het )?{ONE} {TRIP}|(giao|gui|nhan|ship|cho|toi) (het |du |chung |luon )?{ONE} {TRIP}"
    rf"|cung ({ONE} )?({TRIP}|luc|ngay)|{ONE} {TRIP} (thoi|duy nhat|cho du|la du)|chung ({ONE} )?{TRIP}"
    r"|(khong|dung|k|ko|kg) (duoc |muon |nen )?(chia|tach|giao le)"
    r"|together|all at once|in (one|a single|1) (go|delivery|trip|shipment|batch|drop)"
    r"|(one|a single|1) (delivery|shipment|trip|drop)"
    r"|(not|don.?t|never|cannot|can.?t) (be )?(split|separat\w*))\b"
)
NOT_NEEDED = re.compile(r"\b(khong can|khoi can|khoi|khong nhat thiet|no need|needn.?t|(don|doesn).?t (have|need) to|not necessarily)\b")
EITHER = re.compile(r"\b(cung (duoc|ok\w*|dc|xong|khong sao)|either way|whichever|(is|are|would be) (also )?(fine|ok|okay))\b")
ASKED = re.compile(r"(\?|\bduoc (khong|ko|k|hong|hem)\b)")
# A comma or point inside a number, as in 1.605.000, doesn't end a piece.
JOINT = re.compile(r"(?:(?<!\d)[,.]|[,.](?!\d)|[;:!\n])+|\b(?=(?:nhung|con|rieng|ma|but|except|while|though|however|whereas)\b)")


def clauses(text):
    """Pieces of a message with their own meaning, as spans of the original text."""
    plain, start, out = flat(text), 0, []
    for m in JOINT.finditer(plain):
        out.append((start, m.start()))
        start = m.end()
    out.append((start, len(plain)))
    return [(a, b) for a, b in out if plain[a:b].strip()]


def together(text):
    """Spans where the customer limits goods to one delivery."""
    text = unicodedata.normalize("NFC", text)
    plain, out = flat(text), []
    spans = clauses(text)
    for n, (a, b) in enumerate(spans):
        piece = plain[a:b]
        hit = TOGETHER.search(piece)
        if not hit or NOT_NEEDED.search(piece[: hit.start()]) or EITHER.search(piece[hit.end():]):
            continue
        if ASKED.search(plain[a : b + 1]):
            continue
        out.append((n, a, b))
    return text, spans, out


COMMON = {"bo", "cai", "chiec", "set", "sets", "piece", "pieces", "do", "hang", "size", "the", "and", "mau"}


def words(text):
    return re.findall(r"\w+", text)


def mentions(piece, order, shop):
    """Order lines a piece of text names by product, colour or size. Empty when it names none."""
    from .wording import color

    accented = fold(piece) != piece.casefold().replace("đ", "d")
    norm = (lambda t: unicodedata.normalize("NFC", t.casefold())) if accented else fold
    said = norm(piece)

    def has(phrase):
        return re.search(rf"(?<!\w){re.escape(norm(phrase))}s?(?!\w)", said) is not None

    found = {}
    for key in {x.product for x in order.lines if x.product}:
        p = shop.products.get(key)
        names = {key, *words(p.name), *words(p.name_en or "")} if p else {key}
        score = sum(has(n) or has(n.removesuffix("s")) for n in names if fold(n) not in COMMON)
        if score:
            found[key] = score
    products = {k for k, n in found.items() if n == max(found.values())}
    tones = {x.color for x in order.lines if x.color}
    exact = {t for t in tones if any(has(n) for n in color(t))}
    # "xanh" alone can be navy, green or blue. It covers every one of them in this order.
    loose = {t for t in tones if color(t)[0].split()[0] in ("xanh",) and has("xanh")}
    colors = exact or loose
    sizes = {
        x.size
        for x in order.lines
        if x.size
        and (
            re.search(rf"size\s*{re.escape(x.size)}(?!\w)", piece, re.I)
            or re.search(rf"(?<!\w){re.escape(x.size)}(?!\w)", piece)
        )
    }
    if not (products or colors or sizes):
        return []
    return [
        x.id
        for x in order.lines
        if (not products or x.product in products)
        and (not colors or x.color in colors)
        and (not sizes or x.size in sizes)
    ]


def limits(text, order, shop):
    """Each one-delivery limit in the text, with the order lines it names."""
    text, spans, hits = together(text)
    out = []
    for n, a, b in hits:
        piece = text[a:b]
        ids = mentions(piece, order, shop)
        # "Đồ trắng, size L phải đủ một lần": the item can sit in the piece before.
        if n and not EITHER.search(flat(text[slice(*spans[n - 1])])):
            before = mentions(text[spans[n - 1][0] : b], order, shop)
            ids = before if ids and set(before) < set(ids) else ids or before
        out.append((piece.strip(), ids))
    return out


def narrow(reading, text, order, shop):
    """Keep a limit the reader lost. Only ever adds a restriction or makes one checkable.

    A model can hear "black can come in parts, but white must arrive together" and report plain
    permission to split. The words are checked again here, so that reading can't be recorded as is.
    Returns the terms it added or changed.
    """
    try:
        after = apply(order, reading)
    except Blocked:
        after = order
    changed = []

    def checkable(t):
        """A free-form requirement about one delivery becomes one the planner enforces."""
        if t.kind != "other":
            return t
        found = limits(t.text, after, shop)
        ids = [i for _, lines in found for i in lines]
        if not ids:
            return t
        new = Condition(kind="single", lines=list(dict.fromkeys(ids)))
        changed.append(new)
        return new

    reading.conditions = [checkable(t) for t in reading.conditions]
    p = reading.permission
    if p is None:
        return changed
    p.requirements = [checkable(t) for t in p.requirements]
    if p.split and not any(t.kind == "single" for t in [*reading.conditions, *p.requirements]):
        for quote, ids in limits(text, after, shop):
            if not ids and any(t.kind == "other" and t.text in text for t in [*reading.conditions, *p.requirements]):
                continue  # already kept in the customer's own words
            new = Condition(kind="single", lines=ids) if ids else Condition(kind="other", text=quote)
            p.requirements.append(new)
            changed.append(new)
    return changed
