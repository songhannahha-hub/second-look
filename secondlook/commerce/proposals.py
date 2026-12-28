"""Untrusted model proposals have a read-only validation path, never a command dispatcher."""

import re
from collections import Counter
from typing import Literal

from pydantic import Field

from .changes import Blocked, require
from .commands import Command
from .engine import transition
from .models import Amount, Model, Order, Reading, Text, Workspace


class Number(Model):
    start: Amount
    end: Amount
    role: Literal[
        "operation",
        "total",
        "price",
        "date",
        "phone",
        "address",
        "measurement",
        "past",
        "other",
    ]


class Spoken(Model):
    quote: str
    role: Literal["operation", "total"]


class Carried(Model):
    """Digits from an earlier unclear message that this message finally explains."""

    message: Amount
    roles: list[str]


class Proposal(Model):
    expected: Amount
    chat: Text
    reading: Reading
    numbers: list[Number]
    spoken: list[Spoken] = Field(default_factory=list)
    carried: list[Carried] = Field(default_factory=list)


class Unsupported(Blocked):
    """The change is possible, but its numbers are not literally in the message."""


def supported(ok, reason):
    if not ok:
        raise Unsupported(reason)


class Preview(Model):
    version: int
    proposed: Order
    needs_human_review: bool = True


def validate(w: Workspace, p: Proposal) -> Preview:
    r = p.reading
    tokens = {
        (m.start(), m.end()): m.group()
        for m in re.finditer(r"\d+(?:[.,]\d+)*", r.evidence.quote)
    }
    supported(
        len(tokens) == len(p.numbers)
        and set(tokens) == {(n.start, n.end) for n in p.numbers},
        "Account for every numeric span exactly once",
    )
    values = Counter()
    for n in p.numbers:
        if n.role in ("operation", "total"):
            raw = tokens[n.start, n.end]
            require(
                re.fullmatch(r"[0-9]{1,6}|[0-9]{1,3}[.,][0-9]{3}", raw),
                "Clarify numeric grouping",
            )
            values[n.role, int(raw.replace(".", "").replace(",", ""))] += 1
    waiting = w.chats[p.chat].unresolved if p.carried else []
    require(
        [x.message for x in p.carried] == r.settles
        and all(x.message in waiting for x in p.carried),
        "Only an unclear earlier message can be carried forward",
    )
    for x in p.carried:
        text = w.chats[p.chat].messages[x.message].text
        found = re.findall(r"\d+(?:[.,]\d+)*", text)
        require(len(found) == len(x.roles), "Account for every carried number")
        for raw, role in zip(found, x.roles):
            if role in ("operation", "total"):
                require(re.fullmatch(r"[0-9]{1,6}|[0-9]{1,3}[.,][0-9]{3}", raw), "Clarify numeric grouping")
                values[role, int(raw.replace(".", "").replace(",", ""))] += 1
    expected = Counter(
        ("operation", op.quantity) for op in r.operations if op.quantity is not None
    )
    expected.update(("operation", op.factor) for op in r.operations if op.factor)
    import unicodedata

    words = {
        "đôi": 2,
        "double": 2,
        "twice": 2,
        "triple": 3,
        "chục": 10,
        "tá": 12,
        "nửa chục": 5,
        "trăm rưỡi": 150,
    }
    digits = ["không", "một", "hai", "ba", "bốn", "năm", "sáu", "bảy", "tám", "chín"]
    for i, word in enumerate(digits):
        words[word] = i
        for tens in range(1, 10):
            prefix = "mười" if tens == 1 else digits[tens] + " mươi"
            words[prefix] = 10 * tens
            if i:
                words[
                    prefix
                    + " "
                    + ("lăm" if i == 5 else "mốt" if i == 1 and tens > 1 else word)
                ] = 10 * tens + i
    text = unicodedata.normalize("NFC", r.evidence.quote.casefold())
    occupied = set()
    for ref in p.spoken:
        word = unicodedata.normalize("NFC", ref.quote.casefold())
        hits = list(re.finditer(r"(?<!\w)" + re.escape(word) + r"(?!\w)", text))
        supported(word in words and len(hits) == 1, "Clarify written numeral")
        positions = set(range(*hits[0].span()))
        supported(not positions & occupied, "Repeated numeral")
        occupied.update(positions)
        values[ref.role, words[word]] += 1
    if r.total is not None:
        expected["total", r.total] += 1
    supported(values == expected, "Clarify unsupported quantity or written numeral")
    trial = transition(
        w,
        Command(
            key="preview",
            expected=p.expected,
            chat=p.chat,
            action={"kind": "interpret", "reading": r},
        ),
    )
    chat = trial.chats[p.chat]
    return Preview(
        version=w.version,
        proposed=chat.simulations[-1].order
        if r.intent == "hypothetical"
        else chat.order,
    )
