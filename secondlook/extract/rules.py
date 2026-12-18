"""A turn-aware rules extractor: the strongest conventional alternative I could
write from POLICY.md and the demo and dev threads only.

Unlike the supplied SQL it reads messages in order, keeps the latest instruction,
links a short reply to the question before it, ignores sentences about past or
other orders, and points at the words behind every field.

Tuned on demo + dev. It was frozen before it was first scored on test.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field

from ..domain import Extraction, Message, OrderThread, Span, Superseded

# ------------------------------------------------------------------- folding


# Dropping accents merges words that mean opposite things. Where the writer did
# type the accent, keep them apart (same length, so positions still line up):
# "đừng" (don't) / "đúng" (exactly, right), and "bỏ" (drop) / "bộ" (pack).
DISTINCT = {"đừng": "dxng", "đúng": "dzng", "bỏ": "bx"}


def fold(text: str) -> str:
    """Lowercase without accents, one output character per input character."""
    out = []
    for ch in text:
        base = unicodedata.normalize("NFD", ch)[0].lower()
        out.append("d" if base == "đ" else base if len(base) == 1 else ch)
    folded = "".join(out)
    for word, code in DISTINCT.items():
        for m in re.finditer(rf"\b{word}\b", text.lower()) if len(text.lower()) == len(text) else ():
            folded = folded[: m.start()] + code + folded[m.end() :]
    return folded


WORDS = {"mot": 1, "hai": 2, "ba": 3, "bon": 4, "tu": 4, "nam": 5, "sau": 6, "bay": 7, "tam": 8, "chin": 9, "muoi": 10}
NUM = r"(?:\d{1,5}|" + "|".join(WORDS) + r")"
UNIT = r"(?:bo|sets?|combos?|packs?)"
TRIP = r"(?:chuyen|dot|lan|luot|xe|phat|drops?|deliver(?:y|ies)|shipments?|trips?)"
TAIL = rf"(?:\s+(?P<tail>ruoi|[1-9]|{'|'.join(WORDS)}))?"  # "tram hai" is 120, "tram ruoi" is 150
PACKS = re.compile(rf"\b(?:(?P<n>{NUM})(?:\s+(?P<mult>chuc|tram){TAIL})?|(?P<mult1>chuc|tram){TAIL.replace('tail', 'tail1')})\s+(?:mixed\s+)?{UNIT}\b")
BARE = re.compile(rf"\b(?P<n>\d{{1,5}}|{'|'.join(WORDS)})(?:\s+(?P<mult>chuc|tram))?\b(?!\s*(?:{TRIP}|p\b|phut|gio|h\b|slot|nguoi|kho|ben|thung|hoa don|bich|cai hoa))")
PIECES = re.compile(rf"\b{NUM}(?:\s+(?:chuc|tram))?\s+(?:cai|chiec|ao|quan|pcs|pieces|units)\b")

ONE = re.compile(
    rf"\b(?:1|mot|one|single)\s+{TRIP}\b|\bone consignment\b|\b(?:gom|gop)\b|\bgiao chung\b|\bdi chung\b|\bcung (?:mot )?luc\b"
    r"|\b(?:giao|nhan|di|gui)\s+(?:\w+\s+){0,2}(?:mot the|tron goi|nguyen lo|mot cuc|1 cuc)\b"
    r"|\b(?:khong|ko|dxng|dung|khoi|k)\s+(?:nhan le|giao le|chia|tach)\b|\bno (?:partials?|split)\b|\ball together\b|\bin one go\b"
)
MANY = re.compile(
    rf"\b(?:[2-9]|hai|ba|may|nhieu|vai|two|several|multiple)\s+{TRIP}\b"
    r"|\b(?:giao|gui|nhan|di)\s+(?:\w+\s+){0,3}truoc\b.*\b(?:con lai|phan sau|giao not|sau)\b"
    r"|\b(?:giao|chia|tach|di)\s+(?:lam (?:2|hai)|doi|dan|rai)\b(?!\s*(?:hoa don|bill|thung|bich))|\bco (?:bao )?nhieu giao (?:truoc )?(?:bao )?nhieu\b"
    r"|\b(?:phan )?con lai\s+(?:\w+\s+){0,2}(?:sau|giao not|gui sau)\b|\bphan sau\b"
    r"|\bpartial (?:deliver\w+|shipments?) (?:is |are )?(?:ok|fine|allowed|accepted)\b|\bsplit (?:is )?(?:ok|fine)\b"
)
SPLIT_WORD = re.compile(r"\b(?:tach|chia|split)\b")
NOT_DELIVERY = re.compile(r"\b(?:hoa don|bill|invoices?|thung|bich|bao bi|tui|cartons?|ghi chu|dia chi|phieu)\b")
DELIVERY = re.compile(rf"\b(?:giao|{TRIP})\b")
WAREHOUSE_ONLY = re.compile(r"\bkho\b")
HUB1 = re.compile(
    r"\b(?:dzng|dung|chi|chi lay|chi nhan|duyet|only)\b[^.?!]*\b(?:kho|hub|warehouse)\s*(?:so\s*)?(?:1|mot)\b"
    r"|\b(?:kho|hub)\s*(?:so\s*)?(?:1|mot)\s+(?:thoi|only)\b"
    r"|\b(?:khong|dxng|dung|ko)\s+(?:lay|nhan)\b[^.?!]*\bkho\s*(?:so\s*)?(?:2|hai)\b|\bkho\s*(?:so\s*)?(?:2|hai)\s+(?:dxng|dung|khong|ko)\s+lay\b"
)
# Sentences about something other than this order.
ELSEWHERE = re.compile(
    r"\b(?:dot|lan|bua|hom|don|ky|tuan|thang|chuyen)\s+(?:\w+\s+)?(?:roi|truoc)\b|\bhoi truoc\b|\bhom qua\b|\blast (?:time|week|order)\b"
    r"|\bthang sau\b|\btuan sau\b|\bdon (?:khac|kia)\b"
)
CANCEL = re.compile(r"\bhuy\b|\bbx (?:ma|don|phieu|luon)\b|(?:^|\bthoi )\s*bo (?:ma|don|phieu|luon)\b|\bkhong (?:lay|dat)(?: \w+)? nua\b|\bkhoi (?:lay|dat)\b|\bcancel\b")
INQUIRY = re.compile(
    r"\bhoi (?:de|thoi|gia|cho biet|tham)\b|\bxin (?:bao )?gia\b|\bbao gia (?:giup|cho|gium)\b|\btham khao\b"
    r"|\bchua (?:giu|chot|dat|len don)\b|\bkhoan (?:chot|giu|len don|dat)\b|\bco san (?:khong|ko|hong|k)\b|\bxoay (?:duoc|dc) (?:khong|ko|hong)\b"
    r"|\bjust (?:asking|checking)\b|\bquote only\b"
)
COMMIT = re.compile(r"\b(?:chot (?:luon|nha|di|don|nhe)|len don (?:luon|di|nha|giup)|dat luon|lay luon)\b")
HOLD_ON = re.compile(r"^\s*khoan\b(?!\s+(?:chot|giu|len|dat))")
YES = re.compile(r"^\s*(?:u|uh|uhm?|uhu|o ha|ok\w*|oke?y?|duoc|dc|(?:dzng|dung)(?: roi)?|chuan|vang|yes|dong y|nhat tri)\b(?!\s*(?:khong|ko))")
NO = re.compile(r"^\s*(?:khong|ko|k|hong|no|dxng)\b")
NOT_YET = re.compile(
    r"\bde (?:chi|anh|c|a|em|lat|minh)\b.*\b(?:hoi|coi|xem|check|mo|kiem|tinh|bao)\b|\blat\b|\bcho (?:c|a|chi|anh|minh) (?:ti|xiu|chut)\b|\b(?:goi|alo|bao|nhan) (?:lai|sau)\b"
)
ADD = re.compile(rf"\b(?:cong|them|lay them|cong them|plus|add)\s+(?:\w+\s+)?{NUM}(?:\s+(?:chuc|tram))?\s+{UNIT}\b")
LESS = re.compile(rf"\b(?:bot|giam bot|tru)\s+{NUM}(?:\s+(?:chuc|tram))?\s+{UNIT}\b")

PO_ONE = re.compile(r"\bsingle (?:delivery|consignment|shipment)\b|\bone (?:consignment|delivery|shipment)\b|\bno (?:partial|split)|\bpartials?\b.*\b(?:prohibited|not (?:allowed|permitted|accepted))\b")
PO_MANY = re.compile(r"\b(?:partial|split) (?:shipments?|deliver(?:y|ies)) (?:are |is )?(?:allowed|permitted|accepted|ok)\b")


def _value(m: re.Match) -> int:
    g = m.groupdict()
    n = 1 if not g["n"] else int(g["n"]) if g["n"].isdigit() else WORDS[g["n"]]
    scale = {"chuc": 10, "tram": 100, None: 1}[g["mult"] or g.get("mult1")]
    tail = g.get("tail") or g.get("tail1")
    extra = 0 if not tail else scale // 2 if tail == "ruoi" else (int(tail) if tail.isdigit() else WORDS[tail]) * scale // 10
    return n * scale + extra


# --------------------------------------------------------------------- state


@dataclass
class State:
    packs: int | None = None
    qty: list[Span] = field(default_factory=list)
    bare: Span | None = None  # a number whose unit nobody has settled
    receipt: str = "unknown"
    rec: list[Span] = field(default_factory=list)
    primary: list[Span] = field(default_factory=list)
    gate: str = "ok"
    gat: list[Span] = field(default_factory=list)
    po_one: Span | None = None
    old: list[Superseded] = field(default_factory=list)
    open: list[str] = field(default_factory=list)
    waiting: str | None = None  # a question the buyer has put off answering
    why: list[str] = field(default_factory=list)


def extract(thread: OrderThread) -> Extraction:
    s = State()
    asked: Message | None = None  # the last thing our side said, awaiting a reply
    for m in thread.messages:
        if m.role == "signed_po":
            _read_po(s, m)
        elif m.role == "sales":
            asked = m
        elif m.role == "buyer":
            _read_buyer(s, m, asked)
            asked = None
        # warehouse and other_order cannot speak for this buyer
    return _finish(s)


def _sentences(text: str) -> list[tuple[str, str]]:
    """(original, folded) pieces split at sentence ends, offsets preserved."""
    folded, out, start = fold(text), [], 0
    for m in re.finditer(r"[.?!\n]+|$", text):
        if text[start : m.start()].strip():
            out.append((text[start : m.end()].strip(), folded[start : m.end()].strip()))
        start = m.end()
    return out


def _read_po(s: State, m: Message) -> None:
    f = fold(m.text)
    if q := PACKS.search(f):
        _set_packs(s, _value(q), Span(message_id=m.id, quote=m.text[q.start() : q.end()]))
    if t := PO_ONE.search(f):
        span = Span(message_id=m.id, quote=m.text[t.start() : t.end()])
        s.po_one = span
        _set_receipt(s, "one", [span], "The signed purchase order requires one delivery.")
    elif t := PO_MANY.search(f):
        s.po_one = None  # a later signed revision can relax an earlier one
        _set_receipt(s, "many", [Span(message_id=m.id, quote=m.text[t.start() : t.end()])], "The signed purchase order allows partial deliveries.")


def _read_buyer(s: State, m: Message, asked: Message | None) -> None:
    understood = False
    here = [(o, f) for o, f in _sentences(m.text) if not ELSEWHERE.search(f)]
    understood |= len(here) < len(_sentences(m.text))
    whole = " ".join(f for _, f in here)
    topic, topic_span = _topic(asked)

    if HOLD_ON.match(fold(m.text)) and s.receipt != "unknown" and not s.po_one:
        s.old.append(Superseded(field="delivery", old=s.rec[-1], replaced_by=Span(message_id=m.id, quote=m.text), reason="The buyer asked to pause."))
        s.receipt, s.rec, understood = "unknown", [], True

    # ---- is there still an order?
    for rx, gate, why in ((CANCEL, "cancel", "The buyer withdrew the order."), (INQUIRY, "check", "The buyer is asking, not ordering.")):
        for o, f in here:
            if rx.search(f):
                s.gate, s.gat, understood = gate, [Span(message_id=m.id, quote=o)], True
                s.why.append(why)
    if s.gate == "check" and COMMIT.search(whole) and not INQUIRY.search(whole):
        s.gate, s.gat, understood = "ok", [], True

    # ---- how many packs?
    understood |= _read_quantity(s, m, here, asked)

    # ---- how may it arrive?
    for o, f in here:
        if HUB1.search(f):
            s.primary, understood = [Span(message_id=m.id, quote=o)], True
            s.why.append("The buyer accepts only hub 1 stock.")
    cue = None
    for o, f in here:
        about_paper = NOT_DELIVERY.search(f) and not DELIVERY.search(f)
        if about_paper:
            understood = True
            continue
        # Within a sentence the later phrase wins: "2 boxes ok, but one trip".
        hits = [(x.start(), "one", o) for x in ONE.finditer(f)] + [(x.start(), "many", o) for x in MANY.finditer(f)]
        negated = {x.start() for x in re.finditer(rf"\b(?:dxng|khong|ko|dung(?=\s+(?:giao|chia|tach|gui|de)))\s+(?:\w+\s+){{0,3}}(?=(?:2|hai|may)\s+{TRIP})", f)}
        if hits:
            pos, kind, o = max(hits, key=lambda h: h[0])
            cue = ("one" if negated and kind == "many" else kind, [Span(message_id=m.id, quote=o)])
        elif SPLIT_WORD.search(f) and topic in ("one", "many"):
            cue = ("many", [topic_span, Span(message_id=m.id, quote=o)])
    if cue:
        _set_receipt(s, cue[0], cue[1], f"The buyer {'wants one delivery' if cue[0] == 'one' else 'accepts more than one delivery'}.")
        understood = True
    elif topic in ("one", "many") and not NOT_YET.search(whole):
        head = fold(m.text)
        reply = [topic_span, Span(message_id=m.id, quote=m.text)]
        if YES.match(head):
            _set_receipt(s, topic, reply, "A yes to the delivery question just before it.")
            understood = True
        elif NO.match(head) and topic == "many":
            _set_receipt(s, "one", reply, "A no to the question about splitting the delivery.")
            understood = True
    if NOT_YET.search(whole):
        understood = True
        s.waiting = f"{m.id}: the buyer has put off answering."
    if YES.match(fold(m.text)):
        understood = True
        if topic is None and not cue:
            s.open.append(f"{m.id}: a yes, but no delivery question comes just before it.")
    if not understood:
        s.open.append(f"{m.id}: these rules found nothing they recognise here.")


def _topic(asked: Message | None) -> tuple[str | None, Span | None]:
    """What a bare yes would be agreeing to."""
    if asked is None:
        return None, None
    f, span = fold(asked.text), Span(message_id=asked.id, quote=asked.text)
    if (NOT_DELIVERY.search(f) or WAREHOUSE_ONLY.search(f)) and not (MANY.search(f) or ONE.search(f)):
        return "other", span
    if MANY.search(f):
        return "many", span
    if ONE.search(f):
        return "one", span
    return None, span


def _read_quantity(s: State, m: Message, here: list[tuple[str, str]], asked: Message | None) -> bool:
    found = False
    for o, f in here:
        hits = list(PACKS.finditer(f))
        if hits:
            values = [_value(h) for h in hits]
            span = Span(message_id=m.id, quote=o)
            if ADD.search(f) and s.packs is not None:
                total, ev = s.packs + values[-1], [*s.qty, span]
                s.packs, s.qty = total, ev
                s.why.append(f"Added {values[-1]} packs, making {total}.")
            elif LESS.search(f) and s.packs is not None:
                s.packs, s.qty = s.packs - values[-1], [*s.qty, span]
            elif len(values) > 1 and s.packs == sum(values):
                pass  # "70 packs now, 50 later" restates the order, it does not change it
            else:
                _set_packs(s, values[-1], span)
            s.bare, found = None, True
        elif PIECES.search(f) or (b := BARE.search(f)) and (int(b["n"]) if b["n"].isdigit() else 0 or bool(b["mult"])):
            if s.packs is None:
                s.bare = Span(message_id=m.id, quote=o)
            found = True
    if not found and asked and s.packs is None and YES.match(fold(m.text)):
        offered = [_value(h) for h in PACKS.finditer(fold(asked.text))]
        if len(offered) == 1 and not PIECES.search(fold(asked.text)):
            _set_packs(s, offered[0], Span(message_id=asked.id, quote=asked.text), Span(message_id=m.id, quote=m.text))
            s.bare, found = None, True
    return found


def _set_packs(s: State, n: int, *spans: Span) -> None:
    s.waiting = None
    if s.packs is not None and s.packs != n:
        s.old.append(Superseded(field="quantity", old=s.qty[-1], replaced_by=spans[-1], reason=f"{s.packs} packs became {n}."))
    s.packs, s.qty = n, list(spans)


def _set_receipt(s: State, value: str, spans: list[Span], why: str) -> None:
    s.waiting = None
    if s.po_one and value == "many":
        s.gate, s.gat = "conflict", [s.po_one, spans[-1]]
        s.why.append("The buyer asked for a split that the signed order forbids.")
        return
    if s.gate == "conflict" and value == "one":
        s.gate, s.gat = "ok", []
    if s.receipt not in ("unknown", value):
        s.old.append(Superseded(field="delivery", old=s.rec[-1], replaced_by=spans[-1], reason="A later instruction replaced it."))
    s.receipt, s.rec = value, spans
    s.why.append(why)


def _finish(s: State) -> Extraction:
    if s.waiting:
        s.open.append(s.waiting)
    gate, receipt, rec = s.gate, s.receipt, s.rec
    if s.primary:
        receipt, rec = "primary", s.primary
    if gate == "conflict" and s.po_one:
        receipt, rec = "one", [s.po_one]
    if gate == "ok" and s.packs is None:
        gate = "unit"
        s.gat = [s.bare] if s.bare else []
        s.open.append("The number of complete packs is not confirmed.")
    return Extraction(
        packs=s.packs, receipt=receipt, gate=gate,  # type: ignore[arg-type]
        quantity_evidence=tuple(s.qty), receipt_evidence=tuple(rec), gate_evidence=tuple(s.gat),
        superseded=tuple(s.old), unresolved=tuple(dict.fromkeys(s.open)), reasons=tuple(dict.fromkeys(s.why)),
    )  # fmt: skip
