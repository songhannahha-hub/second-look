"""Wire and persisted contracts. All amounts are integer VND."""

from datetime import date, datetime
from typing import Annotated, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, model_validator


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


Text = Annotated[str, Field(min_length=1, max_length=2000)]
Qty = Annotated[int, Field(strict=True, gt=0, le=100000)]
Amount = Annotated[int, Field(strict=True, ge=0)]
Author = Literal["customer", "merchant", "signed_po"]


class Participant(Model):
    id: Text
    name: Text


class Merchant(Participant):
    exchange: Text | None
    exchange_en: Text | None = Field(default=None, exclude_if=lambda v: v is None)


class Customer(Participant):
    pass


class Evidence(Model):
    message: Amount
    quote: Text


class Message(Model):
    reply_to_offer: Amount | None = None
    author: Author
    text: Text
    at: datetime


class Price(Model):
    retail: Amount
    wholesale: Amount
    threshold: Qty


class Product(Model):
    name: Text
    name_en: Text | None = Field(default=None, exclude_if=lambda v: v is None)
    unit: Text
    price: Price


class Variant(Model):
    product: Text
    color: Text
    size: Text


class Warehouse(Participant):
    pass


class Stock(Model):
    variant: Variant
    warehouse: Text
    available: Amount


class Workshop(Model):
    sku: Text
    quantity: Qty
    ready: date | None = None
    unavailable: bool = False
    source: Text | None = None


class Courier(Model):
    area: Text
    pickup: date
    arrival: date
    source: Text

    @model_validator(mode="after")
    def ordered(self):
        if self.pickup > self.arrival:
            raise ValueError("Arrival precedes pickup")
        return self


class Discount(Model):
    minimum: Amount
    amount: Amount


class RecordSource(Model):
    at: datetime
    merchant: Text
    revision: int


class Shop(Model):
    records: dict[str, RecordSource] = {}
    merchant: Merchant
    warehouse: Warehouse
    products: dict[str, Product]
    stock: dict[str, Stock]
    batches: dict[str, Workshop]
    slots: list[Courier]
    shipping: dict[str, Amount]
    discount: Discount | None = None
    version: int = 0
    today: date
    # Reference notes such as a size chart or fabric. For the merchant's assistant only.
    notes: dict[str, str] = Field(default={}, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def valid(self):
        seen = set()
        for s in self.stock.values():
            key = s.variant.model_dump_json()
            if (
                s.variant.product not in self.products
                or key in seen
                or s.warehouse != self.warehouse.id
            ):
                raise ValueError("Invalid SKU")
            seen.add(key)
        if any(b.sku not in self.stock for b in self.batches.values()):
            raise ValueError("Unknown incoming SKU")
        return self


class RequestedProduct(Model):
    product: Text | None = None
    color: Text | None = None
    size: Text | None = None
    unit: Text | None = None


class Line(RequestedProduct):
    id: Text
    quantity: Qty


class Operation(Model):
    kind: Literal[
        "add",
        "remove",
        "set",
        "increase",
        "decrease",
        "move",
        "attributes",
        "scale",
        "each_add",
        "each_subtract",
        "per_group",
        "copy",
    ]
    ids: list[Text]
    quantity: Qty | None = None
    attributes: RequestedProduct = Field(default_factory=RequestedProduct)
    target: Text | None = None
    factor: Qty | None = Field(default=None, exclude_if=lambda v: v is None)


class Change(Model):
    operations: list[Operation] = []
    total: Qty | None = None


ConditionKind = Literal[
    "before", "by", "after", "free_shipping", "no_extra_fee", "single", "other"
]


class Condition(Model):
    kind: ConditionKind
    day: date | None = None
    # A requirement the engine cannot check itself, kept in the customer's own words.
    text: Text | None = Field(default=None, exclude_if=lambda v: v is None)
    # The order lines a delivery term is about. Empty means the whole order.
    lines: list[Text] = Field(default=[], max_length=60, exclude_if=lambda v: not v)

    @model_validator(mode="after")
    def dated(self):
        if self.lines and self.kind not in ("single", "before", "by", "after"):
            raise ValueError("Only a delivery term can cover some of the lines")
        if (self.kind == "other") != (self.text is not None):
            raise ValueError("Text is for other requirements only")
        if (self.kind in ("before", "by", "after")) != (self.day is not None):
            raise ValueError("Date required only for deadlines")
        return self


class Permission(Model):
    split: bool = False
    requirements: list[Condition] = []
    otherwise_cancel: bool = False


class Preference(Model):
    topic: Text
    value: Text


class Question(Model):
    topic: Text
    evidence: Evidence
    answered_by: int | None = None


class AfterSales(Model):
    kind: Literal["refund", "exchange", "shortage"]
    quantity: Qty | None = None


class Reading(Change):
    evidence: Evidence
    intent: Literal[
        "request",
        "question",
        "report",
        "cancel_request",
        "hypothetical",
        "unknown",
        "confirm",
    ]
    questions: list[Text] = []
    preferences: list[Preference] = []
    conditions: list[Condition] = []
    permission: Permission | None = None
    support: AfterSales | None = None
    area: Text | None = None
    # Only the customer's own words can drop one of their conditions or take back a yes.
    released: list[ConditionKind] = Field(default=[], exclude_if=lambda v: not v)
    withdraws: bool = Field(default=False, exclude_if=lambda v: not v)
    # Set aside because it was unclear. It still blocks confirmation until something settles it.
    unresolved: bool = Field(default=False, exclude_if=lambda v: not v)
    settles: list[int] = Field(default=[], exclude_if=lambda v: not v)
    unread: list[Text] = []


class Release(Model):
    condition: Condition
    message: int
    # The customer removed the items it was about, rather than dropping it in words.
    gone: bool = Field(default=False, exclude_if=lambda v: not v)


class Withdrawn(Model):
    """A permission the customer took back. Kept for the record, never treated as current."""

    permission: Permission
    message: int


class Rescoped(Model):
    """How a term changed when goods moved between lines, so undoing the move restores it."""

    depth: int
    before: Condition
    after: Condition | None


class Order(Model):
    lines: list[Line] = []
    area: Text | None = None


class Revision(Model):
    number: int
    order: Order
    source: Literal["customer", "merchant", "undo", "reject"]
    evidence: Evidence | None = None
    reason: Text | None = None


class Simulation(Model):
    base: int
    order: Order


class SuggestedReply(Model):
    base: int
    text: Text


class PrivateQuestion(Model):
    text: Text
    base: int


class Correction(Change):
    reason: Text


class PO(Model):
    single: bool = True
    lines: list[Line] | None = None


class Drop(Model):
    day: date
    items: dict[str, Qty]


class Plan(Model):
    drops: list[Drop]
    holds: dict[str, Qty]
    prices: dict[str, Amount]
    goods: Amount
    shipping: Amount
    discount: Amount
    total: Amount


class Offer(Model):
    sent: int
    revision: int
    shop_version: int
    order: Order
    plan: Plan
    terms: list[Condition]
    scope: Literal["schedule", "full"]


class Response(Model):
    offer: Amount
    decision: Literal["accept", "refuse"]
    evidence: Evidence


class Approval(Model):
    version: int
    offer: Offer
    acceptance: Response
    merchant: Text


class Conversation(Model):
    customer: Customer
    messages: list[Message] = []
    pending: list[int] = []
    readings: list[Reading] = []
    revisions: list[Revision] = []
    confirmed: Approval | None = None
    approvals: list[Approval] = []
    conditions: list[Condition] = []
    preferences: list[Preference] = []
    permissions: list[Permission] = []
    questions: list[Question] = []
    support: list[AfterSales] = []
    offers: list[Offer] = []
    responses: list[Response] = []
    current: int | None = None
    draft: str = ""
    suggestions: list[SuggestedReply] = []
    private: list[PrivateQuestion] = []
    simulations: list[Simulation] = []
    undo: list[Order] = []
    grant: Literal["none", "extra", "all"] = "none"
    po: PO | None = None
    cancel_requested: bool = False
    po_conflict: bool = False
    review: bool = False
    # Empty values are left out, so workspaces saved before these existed are unchanged.
    recheck: bool = Field(default=False, exclude_if=lambda v: not v)
    cancelled: bool = Field(default=False, exclude_if=lambda v: not v)
    fee_decided: bool = Field(default=False, exclude_if=lambda v: not v)
    support_closed: list[AfterSales] = Field(default=[], exclude_if=lambda v: not v)
    released: list[Release] = Field(default=[], exclude_if=lambda v: not v)
    vouched: list[Condition] = Field(default=[], exclude_if=lambda v: not v)
    withdrawn: list[Withdrawn] = Field(default=[], exclude_if=lambda v: not v)
    rescoped: list[Rescoped] = Field(default=[], exclude_if=lambda v: not v)

    @property
    def order(self):
        return self.revisions[-1].order if self.revisions else Order()

    @property
    def unresolved(self):
        """Customer messages nobody has understood yet, oldest first."""
        settled = {i for r in self.readings for i in r.settles}
        return [
            r.evidence.message
            for r in self.readings
            if r.unresolved and r.evidence.message not in settled
        ]


class Workspace(Model):
    schema_version: Literal[1] = 1
    version: int = 0
    shop: Shop
    chats: dict[str, Conversation] = {}


class Reader(Protocol):
    def read(self, messages: list[Message], order: Order) -> Reading: ...


class Writer(Protocol):
    def write(
        self, order: Order, questions: list[Question], public_facts: dict[str, str]
    ) -> SuggestedReply: ...


class Advice(Model):
    text: Text
    sources: list[Text]
    proposal: Change | None = None


class Assistant(Protocol):
    def ask(
        self, question: PrivateQuestion, context: Conversation, shop: Shop
    ) -> Advice: ...
