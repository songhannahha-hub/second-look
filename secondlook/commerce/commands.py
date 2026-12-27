from datetime import date
from typing import Annotated, Literal

from pydantic import Field

from .models import (
    PO,
    Amount,
    Change,
    Correction,
    Courier,
    Customer,
    Model,
    Price,
    Reading,
    Response,
    Text,
)


class Open(Model):
    kind: Literal["open"]
    customer: Customer


class Incoming(Model):
    kind: Literal["customer"]
    text: Text
    reply_to_offer: Amount | None = None


class Note(Model):
    kind: Literal["private", "sent", "suggest"]
    text: Text
    answers: list[int] = Field(default_factory=list)


class Draft(Model):
    kind: Literal["draft"]
    text: str = Field(max_length=2000)


class Interpret(Model):
    kind: Literal["interpret"]
    reading: Reading


class Edit(Model):
    kind: Literal["correct"]
    correction: Correction


class Trial(Model):
    kind: Literal["simulate"]
    change: Change


class Document(Model):
    kind: Literal["signed_po"]
    text: Text
    terms: PO


class Send(Model):
    kind: Literal["offer"]
    option: Amount
    scope: Literal["schedule", "full"]


class Decide(Model):
    kind: Literal["response"]
    response: Response
    attested: Literal[True]
    questions: list[Text] = Field(default_factory=list)


class Grant(Model):
    kind: Literal["grant"]
    pay: Literal["all", "extra"]


class Simple(Model):
    kind: Literal["undo", "reject_change", "confirm"]


class WorkshopUpdate(Model):
    kind: Literal["workshop"]
    batch: Text
    ready: date | None
    unavailable: bool = False
    source: Text


class Slots(Model):
    kind: Literal["courier"]
    slots: list[Courier] = Field(max_length=30)


class StockUpdate(Model):
    kind: Literal["stock"]
    sku: Text
    available: Amount
    source: Text


class Pricing(Model):
    kind: Literal["price"]
    product: Text
    price: Price
    source: Text


Action = Annotated[
    Open
    | Incoming
    | Note
    | Draft
    | Interpret
    | Edit
    | Trial
    | Document
    | Send
    | Decide
    | Grant
    | Simple
    | WorkshopUpdate
    | Slots
    | StockUpdate
    | Pricing,
    Field(discriminator="kind"),
]


class Command(Model):
    key: Text
    expected: Amount
    chat: Text
    action: Action
