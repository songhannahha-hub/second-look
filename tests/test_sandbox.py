"""Approval, races, retries and release, checked against the rows on disk."""

import sqlite3
import threading

import pytest

from secondlook.domain import Situation
from secondlook.extract import rules, sql_baseline
from secondlook.sandbox import Refused, Sandbox, approval_token

OK = Situation(transfer="confirmed")


@pytest.fixture
def box(tmp_path, mini, threads):
    b = Sandbox(tmp_path / "s.sqlite", mini, {"rules": rules.extract, "sql": sql_baseline.extract})
    b.open_case("A", threads["T02"], OK)
    return b


def yes(b, case="A"):
    d = b.decide(case, "rules")
    return b.approve(case, "rules", "outcome_aware", approval_token(d), "Mai")


def holds(b):
    return b.db.execute("SELECT count(*), coalesce(sum(hub1_packs),0), coalesce(sum(hub2_packs),0) FROM hold").fetchone()[:]


def test_looking_saves_no_hold_and_never_touches_seed_files(box):
    from secondlook.capacity import ROOT

    stat = {p: p.stat().st_mtime_ns for p in (ROOT / "mini").iterdir()}
    for t in ("confirmed", "pending", "closed"):
        box.set_situation("A", Situation(transfer=t))
        box.decide("A", "rules")
    assert holds(box) == (0, 0, 0)
    assert stat == {p: p.stat().st_mtime_ns for p in (ROOT / "mini").iterdir()}


def test_approve_then_apply_then_retry(box):
    a = yes(box)
    first, again = box.apply(a, "k1"), box.apply(a, "k1")
    assert (first.hub1_packs, first.hub2_packs) == (70, 50)
    assert again.hold_id == first.hold_id and again.replayed
    assert holds(box) == (1, 70, 50)
    with pytest.raises(Refused, match="already used"):
        box.apply(a, "k2")


def test_one_key_cannot_mean_two_requests(box, threads):
    a = yes(box)
    box.apply(a, "k1")
    with pytest.raises(Refused) as e:
        box.apply("apr_other", "k1")
    assert e.value.code == "KEY_REUSED"


@pytest.mark.parametrize(
    "change",
    [
        lambda b: b.add_message("A", "buyer", "Thôi lấy 100 bộ nha"),
        lambda b: b.add_message("A", "buyer", "Cảm ơn em"),  # harmless words still void it
        lambda b: b.set_situation("A", Situation(transfer="closed")),
        lambda b: b.set_situation("A", Situation(transfer="confirmed", extra_hold_hub2=1)),
        lambda b: b.competing_hold(b.case("A")[1].card, 1, 0, "other"),
    ],
    ids=["new quantity", "any new message", "transfer closed", "stock held", "another order"],
)
def test_anything_that_moves_voids_the_approval(box, change):
    a = yes(box)
    change(box)
    before = holds(box)
    with pytest.raises(Refused) as e:
        box.apply(a, "k")
    assert e.value.code == "STALE"
    assert holds(box) == before
    assert box.events("A")[-1]["what"] == "refused"


def test_approving_an_old_screen_is_refused(box):
    token = approval_token(box.decide("A", "rules"))
    box.add_message("A", "buyer", "Thôi lấy 100 bộ nha")
    box.decide("A", "rules")
    with pytest.raises(Refused) as e:
        box.approve("A", "rules", "outcome_aware", token, "Mai")
    assert e.value.code == "CHANGED"


def test_only_supported_plans_can_be_approved(box):
    d = box.decide("A", "sql")
    with pytest.raises(Refused):
        box.approve("A", "sql", "outcome_aware", approval_token(d), "Mai")
    box.set_situation("A", Situation(transfer="closed"))
    with pytest.raises(Refused):
        yes(box)


def test_two_orders_racing_for_the_last_packs(tmp_path, mini, threads):
    """Two processes' worth of connections, one file, 120 packs, two orders of 120."""
    path = tmp_path / "race.sqlite"
    boxes = [Sandbox(path, mini, {"rules": rules.extract}) for _ in range(2)]
    ids = []
    for b, case in zip(boxes, "AB", strict=True):
        b.open_case(case, threads["T02"], OK)
        ids.append(yes(b, case))
    results, gate = [], threading.Barrier(2)

    def go(b, a, key):
        gate.wait()
        try:
            results.append(b.apply(a, key).hold_id)
        except Refused as r:
            results.append(r.code)

    ts = [threading.Thread(target=go, args=(b, a, f"k{i}")) for i, (b, a) in enumerate(zip(boxes, ids, strict=True))]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(r == "STALE" for r in results) == [False, True]
    assert holds(boxes[0]) == (1, 70, 50)


def test_a_failure_halfway_leaves_nothing(box, monkeypatch):
    a = yes(box)
    monkeypatch.setattr(box, "_log", lambda *x: (_ for _ in ()).throw(RuntimeError("disk full")))
    with pytest.raises(RuntimeError):
        box.apply(a, "k")
    assert holds(box) == (0, 0, 0)


def test_a_case_does_not_compete_with_its_own_hold(box):
    box.apply(yes(box), "k")
    assert box.decide("A", "rules").capacity.total == 120
    assert box.other_holds(box.case("A")[1].card, "B") == {1: 70, 2: 50}
    with pytest.raises(Refused, match="already holds"):
        yes(box)


def test_release_and_reset_keep_the_history(box):
    h = box.apply(yes(box), "k")
    box.add_message("A", "buyer", "Thôi lấy 100 bộ nha")
    assert box.active_hold("A")["outdated"]
    box.release(h.hold_id)
    with pytest.raises(Refused):
        box.release(h.hold_id)
    assert box.active_hold("A") is None
    box.competing_hold(box.case("A")[1].card, 10, 0, "x")
    assert box.release_all() == 1
    assert {"approved", "held", "released", "reset"} <= {e["what"] for e in box.events("A")}
    for table in ("hold", "approval", "event"):
        with pytest.raises(sqlite3.IntegrityError, match="append-only"):
            box.db.execute(f"DELETE FROM {table}")


def test_changing_the_situation_never_reads_the_conversation_again(tmp_path, mini, threads):
    calls = []
    b = Sandbox(tmp_path / "s", mini, {"rules": lambda t: calls.append(1) or rules.extract(t)})
    b.open_case("A", threads["T02"], OK)
    for t in ("confirmed", "pending", "closed"):
        b.set_situation("A", Situation(transfer=t))
        b.decide("A", "rules")
        b.decide("A", "rules", "ask_if_missing")
    assert len(calls) == 1
    b.add_message("A", "buyer", "Ừ")
    b.decide("A", "rules")
    assert len(calls) == 2


def test_a_still_possible_plan_is_stale_if_stock_moved(box):
    """100 packs still fit after another order takes 5 at hub 2, and the split is
    even the same. The approver saw different stock, so it is void anyway."""
    box.add_message("A", "buyer", "Thôi lấy 100 bộ nha")
    a = yes(box)
    box.competing_hold(box.case("A")[1].card, 0, 5, "other")
    assert box.decide("A", "rules").can_approve
    with pytest.raises(Refused, match="stock") as e:
        box.apply(a, "k")
    assert e.value.code == "STALE"
