"""Stock numbers against hand arithmetic, not against the query itself."""

import pytest
from pydantic import ValidationError

from secondlook.capacity import ROOT, Inventory, UnknownProduct
from secondlook.domain import ProductCard, Situation

M0 = ProductCard(style="LB-0000", size="M")


def test_matches_hand_calculation(mini):
    c = mini.capacity(M0, explain=True)
    black1 = next(x for x in c.components if (x.hub, x.color) == (1, "black"))
    # INVENTORY.md: 180 on hand, 10 QC, and 60 singles + 25 mixed + 5 solid packs x 3
    assert (black1.on_hand, black1.qc_hold) == (180, 10)
    assert black1.reserved_by == {"singles": 60, "mixed three-packs": 25, "solid three-packs": 15}
    assert black1.free == 180 - 10 - (60 + 25 + 15) == 70
    free = {(x.hub, x.color): x.free for x in c.components}
    assert free == {(1, "black"): 70, (1, "navy"): 140, (1, "grey"): 125, (2, "black"): 50, (2, "navy"): 75, (2, "grey"): 65}
    assert (c.hub1, c.hub2) == (70, 50)


def test_reservation_breakdown_adds_up(mini):
    for c in mini.capacity(M0, explain=True).components:
        assert sum(c.reserved_by.values()) == c.reserved


def test_extra_hold_hits_hub_2_once_per_color(mini):
    c = mini.capacity(M0, extra_hold_hub2=20)
    assert (c.hub1, c.hub2) == (70, 30)
    assert [x.local_hold for x in c.components] == [0, 0, 0, 20, 20, 20]


def test_loose_colors_are_never_pooled_across_hubs(mini):
    c = mini.capacity(M0)
    pooled = min(sum(x.free for x in c.components if x.color == col) for col in ("black", "navy", "grey"))
    assert c.total == 120 and pooled == 120  # equal here only because black binds in both hubs
    c = mini.capacity(M0, sandbox_holds={1: 0, 2: 50})
    assert c.hub2 == 0


def test_holding_more_than_exists_gives_zero_not_negative(mini):
    assert mini.capacity(M0, extra_hold_hub2=5000).hub2 == 0


def test_bad_inputs_are_rejected(mini):
    with pytest.raises(ValueError):
        mini.capacity(M0, extra_hold_hub2=-1)
    with pytest.raises(ValidationError):
        Situation(transfer="closed", extra_hold_hub2=-5)
    with pytest.raises(ValueError):
        Inventory("../eval")
    with pytest.raises(ValidationError):
        ProductCard(style="LB-0000'; DROP", size="M")
    with pytest.raises(UnknownProduct):
        mini.capacity(ProductCard(style="LB-9999", size="M"))


@pytest.mark.skipif(not (ROOT / "full").exists(), reason="full/ is not in version control")
def test_mini_and_full_agree_on_the_example_products(mini, threads):
    full = Inventory("full")
    for card in {t.card for t in threads.values()}:
        a, b = mini.capacity(card), full.capacity(card)
        assert (a.hub1, a.hub2) == (b.hub1, b.hub2)


def test_supplied_capacity_sql_agrees(mini, threads):
    """Two independent queries: the kit's capacity.sql and ours."""
    import duckdb

    db = duckdb.connect()
    db.execute("CREATE TEMP TABLE inputs (case_id TEXT, style TEXT, size TEXT, additional_hold_each_color_hub2 INT)")
    cards = sorted({(t.card.style, t.card.size) for t in threads.values()})
    db.executemany("INSERT INTO inputs VALUES (?,?,?,?)", [(f"{s}{z}{h}", s, z, h) for s, z in cards for h in (0, 20)])
    db.execute((ROOT / "capacity.sql").read_text().replace("@scale", str(ROOT / "mini")))
    theirs = {(c, hub): n for c, hub, n in db.execute("SELECT * FROM limits_by_case").fetchall()}
    for s, z in cards:
        for h in (0, 20):
            c = mini.capacity(ProductCard(style=s, size=z), h)
            assert (c.hub1, c.hub2) == (theirs[f"{s}{z}{h}", 1], theirs[f"{s}{z}{h}", 2])
