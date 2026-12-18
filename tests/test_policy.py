"""The derived policy must equal the supplied table, and earn its extra steps."""

from itertools import product

import duckdb
from hypothesis import given
from hypothesis import strategies as st

from secondlook.capacity import ROOT
from secondlook.domain import ACTIONABLE, Action, Extraction, Situation
from secondlook.policy import World, blocked, candidate_plans, decide, worlds_for

RECEIPTS = ("one", "many", "unknown", "primary")
GATES = ("ok", "cancel", "check", "unit", "conflict")
TRANSFERS = ("confirmed", "pending", "closed")


def ex(packs, receipt="unknown", gate="ok"):
    return Extraction(packs=packs, receipt=receipt, gate=gate)


def test_equals_supplied_route_sql_on_every_combination():
    """Worlds are a derivation, route.sql is a table. 3,900 cases, no exceptions."""
    grid = [
        (f"{i}", p, r, g, t, a, b)
        for i, (p, r, g, t, (a, b)) in enumerate(
            product((None, 1, 30, 69, 70, 71, 100, 119, 120, 121, 130, 500, 7), RECEIPTS, GATES, TRANSFERS, ((70, 50), (70, 30), (30, 49), (1, 0), (120, 0)))
        )
    ]
    db = duckdb.connect()
    db.execute("CREATE TEMP TABLE extracted (case_id TEXT, packs INT, receipt TEXT, gate TEXT)")
    db.execute("CREATE TEMP TABLE inputs (case_id TEXT, transfer TEXT)")
    db.execute("CREATE TEMP TABLE limits_by_case (case_id TEXT, hub INT, capacity INT)")
    db.executemany("INSERT INTO extracted VALUES (?,?,?,?)", [(i, p, r, g) for i, p, r, g, *_ in grid])
    db.executemany("INSERT INTO inputs VALUES (?,?)", [(i, t) for i, _, _, _, t, _, _ in grid])
    db.executemany("INSERT INTO limits_by_case VALUES (?,?,?)", [(i, h, c) for i, *_, a, b in grid for h, c in ((1, a), (2, b))])
    db.execute((ROOT / "route.sql").read_text())
    table = dict(db.execute("SELECT case_id, decision FROM predicted").fetchall())
    assert len(table) == len(grid) == 3900
    wrong = [g for g in grid if decide(ex(g[1], g[2], g[3]), g[5], g[6], Situation(transfer=g[4])).action != table[g[0]]]
    assert wrong == []


@given(st.integers(1, 300), st.integers(1, 150), st.integers(0, 150), st.sampled_from(RECEIPTS), st.sampled_from(TRANSFERS))
def test_an_actionable_plan_is_allowed_in_every_world(packs, a, b, receipt, transfer):
    r = decide(ex(packs, receipt), a, b, Situation(transfer=transfer))
    if r.action in ACTIONABLE:
        assert r.plan.packs == packs and r.plan.hub1_packs <= a and r.plan.hub2_packs <= b
        assert all(blocked(r.plan, w) is None for w in worlds_for(receipt, transfer))


@given(st.integers(1, 300), st.integers(1, 150), st.integers(0, 150), st.sampled_from(TRANSFERS))
def test_we_ask_only_when_the_answer_changes_the_outcome(packs, a, b, transfer):
    """The central claim, checked by answering the question both ways."""
    s = Situation(transfer=transfer)
    asked = decide(ex(packs, "unknown"), a, b, s).action is Action.ASK_DELIVERY
    yes, no = decide(ex(packs, "many"), a, b, s).action, decide(ex(packs, "one"), a, b, s).action
    if asked:
        assert yes != no
    if yes is no:
        assert not asked


def test_policies_share_every_gate_and_differ_only_on_open_permission():
    for p, r, g, t in product((None, 60, 120, 130), RECEIPTS, GATES, TRANSFERS):
        outs = {decide(ex(p, r, g), 70, 50, Situation(transfer=t), pol).action for pol in ("outcome_aware", "ask_if_short", "ask_if_missing")}
        if g != "ok" or p is None or r != "unknown":
            assert len(outs) == 1


def test_the_middle_policy_is_not_a_straw_man():
    closed = Situation(transfer="closed")
    assert decide(ex(60), 70, 50, closed, "ask_if_missing").action is Action.ASK_DELIVERY
    assert decide(ex(60), 70, 50, closed, "ask_if_short").action is Action.PRIMARY


def test_no_plan_ever_uses_hub_2_alone_or_ships_short():
    for p in range(1, 200):
        for plan in candidate_plans(p, 70, 50):
            assert plan.packs == p and plan.hub1_packs > 0
    assert candidate_plans(50, 0, 50) == []


def test_imagining_a_yes_changes_nothing():
    e = ex(120)
    before = e.model_dump_json()
    r = decide(e, 70, 50, Situation(transfer="closed"))
    assert World(receipt="many", transfer="closed") in r.worlds
    assert e.model_dump_json() == before and e.receipt == "unknown"
