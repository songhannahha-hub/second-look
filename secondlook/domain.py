"""Shared vocabulary. No I/O and no decisions in this file."""

from __future__ import annotations

import hashlib
import json
import unicodedata
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Record(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


def digest(obj: Any) -> str:
    if isinstance(obj, BaseModel):
        obj = obj.model_dump(mode="json")
    raw = json.dumps(obj, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode()).hexdigest()[:20]


# ------------------------------------------------------------------- inputs

Role = Literal["buyer", "sales", "signed_po", "warehouse", "other_order"]
# Who can bind this order. Roles come from application metadata, never from
# anything a message says about itself.
AUTHORITY: frozenset[str] = frozenset({"buyer", "signed_po"})


class Message(Record):
    id: str = Field(min_length=1, max_length=40)
    role: Role
    text: str = Field(min_length=1, max_length=2000)

    @field_validator("text")
    @classmethod
    def _nfc(cls, v: str) -> str:
        # One code point per accented letter, so a quote and its source compare
        # equal and folded text keeps the same character positions.
        return unicodedata.normalize("NFC", v)


class ProductCard(Record):
    style: str = Field(pattern=r"^LB-\d{4}$")
    size: Literal["M", "L", "XL", "XXL", "3XL"]


class Situation(Record):
    """Operational facts. They come from dispatch and the warehouse, not the chat."""

    transfer: Literal["confirmed", "pending", "closed"]
    extra_hold_hub2: int = Field(default=0, ge=0, le=100_000)  # units of EACH color


class OrderThread(Record):
    card: ProductCard
    messages: tuple[Message, ...] = Field(min_length=1, max_length=60)

    @field_validator("messages")
    @classmethod
    def _unique_ids(cls, v: tuple[Message, ...]) -> tuple[Message, ...]:
        if len({m.id for m in v}) != len(v):
            raise ValueError("message ids must be unique")
        return v

    def message(self, mid: str) -> Message | None:
        return next((m for m in self.messages if m.id == mid), None)


# --------------------------------------------------------------- extraction

Receipt = Literal["one", "many", "unknown", "primary"]
Gate = Literal["ok", "cancel", "check", "unit", "conflict"]


class Span(Record):
    message_id: str
    quote: str


class Superseded(Record):
    field: Literal["quantity", "delivery", "order"]
    old: Span
    replaced_by: Span | None = None
    reason: str


class Extraction(Record):
    """What an extractor believes the order currently says, and where it says so."""

    packs: int | None
    receipt: Receipt
    gate: Gate
    quantity_evidence: tuple[Span, ...] = ()
    receipt_evidence: tuple[Span, ...] = ()
    gate_evidence: tuple[Span, ...] = ()
    superseded: tuple[Superseded, ...] = ()
    unresolved: tuple[str, ...] = ()
    reasons: tuple[str, ...] = ()
    cites_evidence: bool = True  # the supplied SQL baseline cannot


# ----------------------------------------------------------------- decisions


class Action(StrEnum):
    PRIMARY = "primary"
    CONSOLIDATE = "consolidate"
    TWO_DROPS = "two_drops"
    VERIFY_TRANSFER = "verify_transfer"
    ASK_DELIVERY = "ask_delivery"
    ASK_UNIT = "ask_unit"
    DEFER = "defer"
    CANCEL = "cancel"
    QUOTE = "quote"
    REVIEW_PO = "review_po"
    # Not in the supplied policy: the extraction itself failed a safety check.
    HUMAN_REVIEW = "human_review"


ACTIONABLE = frozenset({Action.PRIMARY, Action.CONSOLIDATE, Action.TWO_DROPS})
ASKS_BUYER = frozenset({Action.ASK_DELIVERY, Action.ASK_UNIT})


class Issue(Record):
    code: str
    message: str


class Plan(Record):
    kind: Literal["primary", "consolidate", "two_drops"]
    hub1_packs: int = Field(ge=0)
    hub2_packs: int = Field(ge=0)
    buyer_deliveries: int

    @property
    def packs(self) -> int:
        return self.hub1_packs + self.hub2_packs
