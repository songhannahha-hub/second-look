"""Untrusted model proposals have a read-only validation path, never a command dispatcher."""

import re
from collections import Counter
from typing import Literal

from .changes import require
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


class Proposal(Model):
    expected: Amount
    chat: Text
    reading: Reading
    numbers: list[Number]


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
    require(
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
    expected = Counter(
        ("operation", op.quantity) for op in r.operations if op.quantity is not None
    )
    if r.total is not None:
        expected["total", r.total] += 1
    require(values == expected, "Clarify unsupported quantity or written numeral")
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
