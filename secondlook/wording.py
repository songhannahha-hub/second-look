"""The exact next message, in ordinary Southern Vietnamese.

Templates, not generated prose, so nothing here can promise stock or a date.
Buyer questions and dispatch questions are separate channels. Nothing is sent.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Literal

from .domain import Action, OrderThread, Plan, Record


class Draft(Record):
    to: Literal["buyer", "dispatch"]
    text: str
    gloss_en: str


def address(thread: OrderThread) -> str | None:
    """'chị' or 'anh' if the conversation settles it, else None. Never guessed."""
    votes = {"chị": 0, "anh": 0}
    for m in thread.messages:
        if m.role not in ("buyer", "sales"):
            continue
        for w in re.findall(r"\w+", unicodedata.normalize("NFC", m.text).lower()):
            if w in ("chị", "chi", "c"):
                votes["chị"] += 1
            elif w in ("anh", "a"):
                votes["anh"] += 1
    if votes["chị"] == votes["anh"]:
        return None
    return max(votes, key=votes.__getitem__)


def draft(action: Action, thread: OrderThread, split: Plan | None) -> Draft | None:
    you = address(thread)
    hello, end = (f"{you.capitalize()} ơi, ", f" {you}?") if you else ("Dạ, ", " ạ?")
    if action is Action.ASK_DELIVERY and split:
        a, b = split.hub1_packs, split.hub2_packs
        return Draft(
            to="buyer",
            text=f"{hello}bên em giao {a} bộ trước, {b} bộ còn lại giao chuyến sau được không{end}",
            gloss_en=f"Could we deliver {a} packs first and the other {b} in a later delivery?",
        )
    if action is Action.ASK_DELIVERY:  # a conventional policy asking before it has checked stock
        return Draft(to="buyer", text=f"{hello}bên em giao làm hai chuyến được không{end}", gloss_en="Could we deliver in two trips?")
    if action is Action.ASK_UNIT:
        return Draft(
            to="buyer",
            text=f"{hello}số lượng mình tính theo bộ ba hay cái rời vậy{end}",
            gloss_en="Are you counting in three-packs or single pieces?",
        )
    if action is Action.VERIFY_TRANSFER and split:
        a, b = split.hub1_packs, split.hub2_packs
        return Draft(
            to="dispatch",
            text=f"Kho 2 chuyển kịp {b} bộ về kho 1 để giao chung với {a} bộ trong một chuyến không?",
            gloss_en=f"Can hub 2 move {b} packs to hub 1 in time to go out with {a} packs in one delivery?",
        )
    return None
