"""Would the answer change what we do? Decide by trying every answer.

An unresolved fact opens more than one *world*. For each world we work out which
plans are allowed, then:

* a plan allowed in every world needs no question, whatever the answer is;
* if no world allows any plan, no answer can help, so don't ask;
* otherwise the uncertainty matters. Settle the internal one first, because
  dispatch is cheaper to bother than a customer.

Simulating "the buyer says yes" never records a yes. Worlds are discarded.

``tests/test_policy.py`` proves this derivation equals the supplied route.sql
table on every combination of receipt, gate, transfer and a grid of quantities.
"""

from __future__ import annotations

from itertools import product
from typing import Literal

from .domain import Action, Extraction, Plan, Record, Situation

ClarificationPolicy = Literal["outcome_aware", "ask_if_short", "ask_if_missing"]


class World(Record):
    """One way the open facts could turn out."""

    receipt: Literal["one", "many", "primary"]
    transfer: Literal["confirmed", "closed"]


class Option(Record):
    plan: Plan
    allowed_in: int  # how many worlds allow it
    worlds: int
    blocked_because: tuple[str, ...] = ()


class Route(Record):
    action: Action
    plan: Plan | None = None
    options: tuple[Option, ...] = ()
    worlds: tuple[World, ...] = ()
    why: str
    question_matters: bool | None = None  # None: there was nothing open to ask
    question_note: str = ""


# The merchant's stated order: hub 1 alone, then two drops where the buyer has
# agreed (it avoids an internal transfer), then transfer and deliver once.
PREFERENCE = ("primary", "two_drops", "consolidate")


def candidate_plans(packs: int, hub1: int, hub2: int) -> list[Plan]:
    """Plans the stock allows. Permission is judged separately, per world."""
    if packs <= hub1:
        return [Plan(kind="primary", hub1_packs=packs, hub2_packs=0, buyer_deliveries=1)]
    if packs > hub1 + hub2 or hub1 == 0:
        return []
    rest = packs - hub1
    return [
        Plan(kind="two_drops", hub1_packs=hub1, hub2_packs=rest, buyer_deliveries=2),
        Plan(kind="consolidate", hub1_packs=hub1, hub2_packs=rest, buyer_deliveries=1),
    ]


def blocked(plan: Plan, w: World) -> str | None:
    if plan.kind == "primary":
        return None
    if w.receipt == "primary":
        return "the buyer only accepts stock from hub 1"
    if plan.kind == "two_drops" and w.receipt != "many":
        return "the buyer wants one delivery"
    if plan.kind == "consolidate" and w.transfer != "confirmed":
        return "hub 2 cannot transfer in time"
    return None


def worlds_for(receipt: str, transfer: str) -> list[World]:
    receipts = ("one", "many") if receipt == "unknown" else (receipt,)
    transfers = ("confirmed", "closed") if transfer == "pending" else (transfer,)
    return [World(receipt=r, transfer=t) for r, t in product(receipts, transfers)]  # type: ignore[arg-type]


def decide(
    ex: Extraction, hub1: int, hub2: int, situation: Situation, policy: ClarificationPolicy = "outcome_aware"
) -> Route:
    # These gates are identical for every clarification policy.
    if ex.gate == "cancel":
        return Route(action=Action.CANCEL, why="The buyer withdrew this order.")
    if ex.gate == "check":
        return Route(action=Action.QUOTE, why="The buyer is asking, not ordering. Nothing is held.")
    if ex.gate == "conflict":
        return Route(action=Action.REVIEW_PO, why="The buyer's message breaks the signed purchase order.")
    if ex.gate == "unit" or ex.packs is None:
        return Route(action=Action.ASK_UNIT, why="The number of packs is not settled.", question_matters=True)

    worlds = worlds_for(ex.receipt, situation.transfer)
    plans = candidate_plans(ex.packs, hub1, hub2)
    options = []
    for p in plans:
        reasons = [blocked(p, w) for w in worlds]
        options.append(
            Option(
                plan=p, worlds=len(worlds), allowed_in=reasons.count(None),
                blocked_because=tuple(dict.fromkeys(r for r in reasons if r)),
            )
        )  # fmt: skip
    permission_open = ex.receipt == "unknown"

    def route(action: Action, why: str, plan: Plan | None = None, matters: bool | None = None, note: str = "") -> Route:
        return Route(
            action=action, plan=plan, options=tuple(options), worlds=tuple(worlds), why=why,
            question_matters=matters if permission_open else None, question_note=note if permission_open else "",
        )  # fmt: skip

    # Two conventional comparisons. Both ask about an empty field; the second at
    # least checks that hub 1 is short before doing so.
    short = ex.packs > hub1
    if permission_open and (policy == "ask_if_missing" or (policy == "ask_if_short" and short)):
        return route(Action.ASK_DELIVERY, "The buyer has not said whether two deliveries are acceptable.", matters=None)

    certain = {o.plan.kind: o.plan for o in options if o.allowed_in == o.worlds}
    for kind in PREFERENCE:
        if kind in certain:
            return route(Action(kind), _why_plan(certain[kind]), certain[kind], False,
                         "Both answers lead to the same plan, so there is nothing to ask.")  # fmt: skip

    if not any(o.allowed_in for o in options):
        why = _why_nothing(ex, hub1, hub2)
        return route(Action.DEFER, why, matters=False, note="No answer would make this order possible, so asking would only raise hopes.")

    if situation.transfer == "pending":
        return route(Action.VERIFY_TRANSFER, "Dispatch has not confirmed the transfer, and that may settle this.", matters=False,
                     note="Dispatch can settle this first. Ask the buyer only if the transfer falls through.")  # fmt: skip
    return route(Action.ASK_DELIVERY, "The transfer is closed, so the buyer's answer decides it.", matters=True,
                 note="A yes allows two deliveries. A no means the order cannot be met in full.")  # fmt: skip


def _why_plan(p: Plan) -> str:
    if p.kind == "primary":
        return f"Hub 1 can make all {p.hub1_packs} packs."
    if p.kind == "two_drops":
        return f"The buyer accepts two deliveries: {p.hub1_packs} packs, then {p.hub2_packs}."
    return f"Hub 2 can transfer {p.hub2_packs} packs in time to join {p.hub1_packs} at hub 1, so the buyer still gets one delivery."


def _why_nothing(ex: Extraction, hub1: int, hub2: int) -> str:
    if ex.packs > hub1 + hub2:
        return f"Both hubs together can make {hub1 + hub2} of {ex.packs} packs."
    if ex.receipt == "primary":
        return f"The buyer only accepts hub 1 stock, and hub 1 can make {hub1} of {ex.packs} packs."
    return "The buyer needs one delivery and hub 2 cannot transfer in time."
