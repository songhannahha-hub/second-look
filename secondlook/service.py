"""The one pipeline. CLI, API, web page, Skill and experiments all call ``review``.

    messages -> extractor -> evidence checks -> stock -> possible worlds -> action
"""

from __future__ import annotations

from collections.abc import Callable

from . import POLICY_VERSION
from .capacity import Capacity, Inventory
from .domain import ACTIONABLE, Action, Extraction, Issue, OrderThread, Plan, Record, Situation, digest
from .evidence import check
from .policy import ClarificationPolicy, Option, Route, World, decide
from .wording import Draft, draft

Extractor = Callable[[OrderThread], Extraction]

NEXT_PARTY = {
    Action.PRIMARY: "you approve the plan",
    Action.CONSOLIDATE: "you approve the plan",
    Action.TWO_DROPS: "you approve the plan",
    Action.VERIFY_TRANSFER: "dispatch",
    Action.ASK_DELIVERY: "the buyer",
    Action.ASK_UNIT: "the buyer",
    Action.DEFER: "you tell the buyer it cannot be filled in full",
    Action.CANCEL: "you close this draft",
    Action.QUOTE: "you reply with availability, holding nothing",
    Action.REVIEW_PO: "whoever owns the signed order",
    Action.HUMAN_REVIEW: "you read the conversation",
}


class ReviewSnapshot(Record):
    """Monotonic revisions supplied only by the transactional sandbox."""

    case_id: str
    case_revision: int
    stock_revision: int
    reader: str


class Decision(Record):
    thread: OrderThread
    situation: Situation
    extractor: str
    policy: ClarificationPolicy
    policy_version: str = POLICY_VERSION
    scale: str
    extraction: Extraction
    evidence_issues: tuple[Issue, ...]
    capacity: Capacity
    action: Action
    plan: Plan | None
    options: tuple[Option, ...]
    worlds: tuple[World, ...]
    why: str
    question_matters: bool | None
    question_note: str
    next_party: str
    draft: Draft | None
    can_approve: bool
    assumptions: tuple[str, ...]
    snapshot: ReviewSnapshot | None = None

    @property
    def binding(self) -> dict[str, object]:
        """Everything an approval is a yes *to*. If any part moves, it is void."""
        return {
            "conversation": digest(self.thread),
            "reading": digest(self.extraction),
            "transfer and holds": digest(self.situation),
            "stock": self.capacity.stock_version,
            "policy": self.policy_version + ":" + self.policy,
            "plan": digest(self.plan) if self.plan else None,
            **(self.snapshot.model_dump() if self.snapshot else {}),
        }


def review(
    thread: OrderThread, situation: Situation, inventory: Inventory, extraction: Extraction, extractor: str,
    policy: ClarificationPolicy = "outcome_aware", sandbox_holds: dict[int, int] | None = None, explain: bool = False,
) -> Decision:  # fmt: skip
    """Pure apart from reading stock. Saves nothing and contacts nobody."""
    issues = check(thread, extraction)
    cap = inventory.capacity(thread.card, situation.extra_hold_hub2, sandbox_holds, explain)
    # An extractor that cites nothing still gets a comparable answer, but it can
    # never be approved. One that cites *wrongly* is stopped before any planning.
    broken = [i for i in issues if i.code != "NO_EVIDENCE"]
    split = None
    if broken:
        route = Route(action=Action.HUMAN_REVIEW, why=broken[0].message)
    else:
        route = decide(extraction, cap.hub1, cap.hub2, situation, policy)
        split = next((o.plan for o in route.options if o.plan.kind == "two_drops"), None)
    return Decision(
        thread=thread, situation=situation, extractor=extractor, policy=policy, scale=inventory.scale,
        extraction=extraction, evidence_issues=tuple(issues), capacity=cap,
        action=route.action, plan=route.plan, options=route.options, worlds=route.worlds, why=route.why,
        question_matters=route.question_matters, question_note=route.question_note,
        next_party=NEXT_PARTY[route.action], draft=draft(route.action, thread, split),
        can_approve=route.action in ACTIONABLE and not issues,
        assumptions=_assumptions(extraction, route),
    )  # fmt: skip


def _assumptions(ex: Extraction, route: Route) -> tuple[str, ...]:
    out = ["The product card, not the chat, sets style, size and color mix."]
    if route.action in ACTIONABLE:
        out.append("Direct deliveries meet the agreed date (fictional policy).")
    if route.plan and route.plan.kind == "consolidate":
        out.append("Dispatch's 'confirmed' means the transfer arrives before the agreed delivery.")
    if ex.receipt == "unknown" and ex.gate == "ok":
        out.append("The buyer has not agreed to two deliveries. Silence is not consent.")
    return tuple(out)
