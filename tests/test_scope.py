"""Terms that cover some of the items. Every phrase here was written for this repository."""

from datetime import date, timedelta

import pytest
from desk_mocks import Queue, reading
from hypothesis import given, settings
from hypothesis import strategies as st
from test_desk import Shop, to_offer
from test_review_findings import chat, hear, sid

from secondlook.commerce.changes import Blocked
from secondlook.commerce.engine import view as engine_view
from secondlook.commerce.fulfillment import broken, review
from secondlook.commerce.models import (
    Condition,
    Conversation,
    Courier,
    Customer,
    Line,
    Order,
    Permission,
    Reading,
    Revision,
)
from secondlook.commerce.scope import limits, narrow
from secondlook.commerce.shop import demo
from secondlook.commerce.wording import Voice, about_items, offer
from secondlook.desk.sample import shop as sample_shop

ORDER = Order(area="city", lines=[
    Line(id="B", product="cotton", color="black", size="L", unit="bộ", quantity=7),
    Line(id="W", product="cotton", color="white", size="L", unit="bộ", quantity=8),
    Line(id="P", product="polo", color="navy", size="M", unit="cái", quantity=3),
])  # fmt: skip


def named(text):
    return [ids for _, ids in limits(text, ORDER, sample_shop())]


@pytest.mark.parametrize("text,ids", [
    ("Đen giao mấy đợt cũng được, riêng đồ trắng phải đủ một lần", ["W"]),
    ("den giao sau cung ok, con trang thi giao 1 lan nha", ["W"]),
    ("Áo polo đừng tách ra nha em, còn lại sao cũng được", ["P"]),
    ("Black can come whenever, but the white sets must arrive together", ["W"]),
    ("Split the rest if you like, just don't split the polos", ["P"]),
    ("Giao 2 lần được, nhưng size M phải tới cùng lúc", ["P"]),
    ("Cả đen lẫn trắng phải giao đủ một lần, polo giao sau", ["B", "W"]),
    ("All the navy ones in one delivery please, others can wait", ["P"]),
])
def test_the_words_name_the_right_lines(text, ids):
    assert ids in named(text)


@pytest.mark.parametrize("text", [
    "Giao 2 lần cũng được em",
    "Trắng giao một lần cũng được, hai lần cũng được",
    "Không cần giao một lần đâu em",
    "Đồ trắng giao một lần được không em?",
    "Two deliveries are fine",
    "You don't have to send the white ones together",
    "Đen với trắng giao lúc nào cũng được",
])
def test_no_limit_is_invented(text):
    assert named(text) == []


def test_a_flattened_permission_is_narrowed_from_the_words():
    text = "Đen giao mấy lần cũng được, nhưng trắng phải đủ một lần"
    r = Reading(evidence={"message": 0, "quote": text}, intent="request", permission=Permission(split=True))
    narrow(r, text, ORDER, sample_shop())
    assert r.permission.requirements == [Condition(kind="single", lines=["W"])]


def test_a_limit_nobody_can_place_is_kept_in_the_customers_words():
    text = "Giao nhiều lần được, nhưng mấy bộ cho cô dâu phải tới cùng lúc"
    r = Reading(evidence={"message": 0, "quote": text}, intent="request", permission=Permission(split=True))
    narrow(r, text, ORDER, sample_shop())
    [t] = r.permission.requirements
    assert t.kind == "other" and t.text in text and "cô dâu" in t.text


def test_a_free_form_requirement_about_one_delivery_becomes_checkable():
    t = "đồ trắng phải đủ một lần"
    r = Reading(evidence={"message": 0, "quote": t}, intent="request", conditions=[{"kind": "other", "text": t}])
    narrow(r, t, ORDER, sample_shop())
    assert r.conditions == [Condition(kind="single", lines=["W"])]


# ---- through the desk: what the merchant sees, what is offered


BLACK_ANY = "Đồ đen giao mấy lần cũng được, còn đồ trắng phải đủ một lần nha em"


def white(d):
    return next(x["id"] for x in d.order["lines"] if x["color"] == "white")


def split_white(d):
    return [o for o in d.order["options"] if sum(white(d) in t["items"] for t in o["drops"]) > 1]


@pytest.mark.parametrize("fields", [
    {"permission": {"split": True}},  # the reader lost the limit
    {"permission": {"split": True, "requirements": [{"kind": "other", "text": "đồ trắng phải đủ một lần"}]}},
    {"conditions": [{"kind": "other", "text": "đồ trắng phải đủ một lần"}]},
])
def test_every_plausible_reading_ends_in_the_same_enforced_term(tmp_path, fields):
    d = Shop(tmp_path / "x.sqlite")
    to_offer(d)
    hear(d, BLACK_ANY, **fields)
    o = d.order
    assert [t["lines"] for t in o["conditions"] if t["kind"] == "single"] == [[white(d)]]
    assert "White" in next(t for t in o["conditions"] if t["kind"] == "single")["label"]["en"]
    assert o["options"] and not split_white(d)
    text = d.reply()["text"]
    assert "come in one delivery, as you asked" in text["en"] or len(o["options"][0]["drops"]) == 1
    if "permission" in fields:
        assert o["permission"]["state"] == "restricted" and "trắng" in o["permission"]["label"]["vi"]


def test_the_merchant_sees_the_limit_before_recording_it(tmp_path):
    d = Shop(tmp_path / "x.sqlite")
    to_offer(d)
    d.desk.gateway.provider = Queue(reading(BLACK_ANY, len(chat(d)[1].messages), permission={"split": True}))
    d.post("customer", text=BLACK_ANY)
    d.post("read")
    held = d.c["pending"]["held"]
    assert held["kind"] == "terms" and held["narrowed"]
    assert "but" in held["says"][0]["en"] and "one delivery" in held["says"][1]["en"]


def test_the_engine_refuses_a_schedule_that_breaks_it(tmp_path):
    d = Shop(tmp_path / "x.sqlite")
    to_offer(d)
    hear(d, BLACK_ANY, permission={"split": True})
    w, c = chat(d)
    options = engine_view(w, c)["review"].options
    bad = next(i for i, p in enumerate(options) if broken(c, p) and any(t.lines for t in broken(c, p)))
    with pytest.raises(Blocked, match="another schedule"):
        d.desk.run(sid(d), "tuan", {"kind": "offer", "option": bad, "scope": "schedule"}, w.version, "bad-offer-1")


def test_when_nothing_keeps_it_the_offer_says_so(tmp_path):
    """Three units are short with no later trip, so white can't arrive together."""
    w = demo()
    w.shop.slots = [Courier(area="city", pickup=date(2026, 12, 30), arrival=date(2026, 12, 30), source="c"), Courier(area="city", pickup=date(2027, 1, 2), arrival=date(2027, 1, 2), source="c")]
    c = Conversation(customer=Customer(id="x", name="x"))
    lines = [Line(id="A", product="cotton", color="black", size="L", unit="bộ", quantity=2), Line(id="W", product="cotton", color="white", size="L", unit="bộ", quantity=9)]
    c.revisions = [Revision(number=0, order=Order(lines=lines, area="city"), source="merchant")]
    c.conditions = [Condition(kind="by", day=date(2026, 12, 30), lines=["W"])]
    w.chats["x"] = c
    w.shop.batches["lot1"].ready, w.shop.batches["lot1"].source = date(2027, 1, 1), "w"
    r = review(w, c)
    assert r.options and all(broken(c, p) for p in r.options)
    vi, en = offer(w.shop, c.order, r.options[0], c.conditions, "schedule", Voice(customer="anh", shop="em"))
    assert "would arrive later than you asked for" in en and "trễ hơn ngày anh cần" in vi


def test_a_vouched_requirement_is_never_promised_beside_a_split():
    from secondlook.commerce.models import Drop, Plan

    plan = Plan(drops=[Drop(day=date(2026, 12, 30), items={"B": 7}), Drop(day=date(2027, 1, 2), items={"W": 8})], holds={}, prices={}, goods=0, shipping=0, discount=0, total=0)
    t = [Condition(kind="other", text="mấy bộ cho cô dâu phải tới cùng lúc"), Condition(kind="other", text="gọi trước khi giao")]
    vi, en = about_items(sample_shop(), ORDER, plan, t, Voice())
    assert "please check that it works for you" in en[0] and "keep to" not in en[0]
    assert "keep to what you asked" in en[1]


# ---- terms follow the goods


def scoped(tmp_path):
    d = Shop(tmp_path / "x.sqlite")
    to_offer(d)
    hear(d, BLACK_ANY, permission={"split": True})
    return d


def single(d):
    return [t.lines for t in chat(d)[1].conditions if t.kind == "single"]


def test_a_term_follows_moved_units_and_undo_restores_it(tmp_path):
    d = scoped(tmp_path)
    w = white(d)
    hear(d, "đổi 3 trắng sang be giúp anh", operations=[{"kind": "move", "ids": [w], "quantity": 3, "target": "be", "attributes": {"color": "beige"}}])
    assert single(d) == [[w, "be"]]
    d.act("undo")
    assert single(d) == [[w]]


def test_removing_the_items_retires_the_term_and_undo_brings_it_back(tmp_path):
    d = scoped(tmp_path)
    w = white(d)
    hear(d, "thôi bỏ đồ trắng đi em", operations=[{"kind": "remove", "ids": [w]}])
    assert single(d) == [] and d.order["released"][-1]["gone"]
    d.act("undo")
    assert single(d) == [[w]] and d.order["released"] == []


def test_a_merchant_correction_cannot_drop_a_customers_term(tmp_path):
    d = scoped(tmp_path)
    d.post("correct", line={"id": white(d), "product": "cotton", "color": "white", "size": "L", "quantity": 0})
    assert single(d) == [[]]  # widened to the whole order, never dropped


def test_taking_back_a_reading_restores_the_permission_it_ended(tmp_path):
    d = Shop(tmp_path / "x.sqlite")
    d.send()
    hear(d, "Giao mấy lần cũng được em", permission={"split": True})
    hear(d, "Thôi giao một lần thôi em", conditions=[{"kind": "single"}])
    assert chat(d)[1].permissions == [] and len(chat(d)[1].withdrawn) == 1
    assert d.order["permission"]["state"] == "withdrawn"
    d.act("reject_reading")
    assert [p.split for p in chat(d)[1].permissions] == [True] and not chat(d)[1].withdrawn


def test_unknown_lines_are_never_guessed(tmp_path):
    d = Shop(tmp_path / "x.sqlite")
    d.send()
    text = "đồ xanh phải giao đủ một lần"
    n = len(chat(d)[1].messages)
    d.desk.gateway.provider = Queue(reading(text, n, conditions=[{"kind": "single", "lines": ["nope"]}]))
    d.post("customer", text=text)
    d.post("read")
    assert d.c["pending"]["held"]["kind"] == "unclear"


def test_a_hand_reading_can_cover_some_items_and_is_checked(tmp_path):
    d = Shop(tmp_path / "x.sqlite")
    to_offer(d)
    d.desk.gateway.provider = None
    d.post("customer", text=BLACK_ANY)
    r = d.post("manual", split=True, expect=409)
    assert r["code"] == "cue" and "number of deliveries" in str(r["cues"])
    d.post("manual", split=True, conditions=[{"kind": "single", "lines": [white(d)]}])
    assert d.order["permission"]["state"] == "restricted" and not split_white(d)


def test_the_private_assistant_sees_the_limit_and_the_withdrawal(tmp_path):
    from secondlook.intelligence.assistant import Route, tools

    d = scoped(tmp_path)
    got = tools(*chat(d), Route(tools=["permissions"]))["permissions"]
    assert got["conditions"][-1].lines == [white(d)] and "excluded" in got["limits_on_permission"]
    hear(d, "Khoan, anh rút lại, đừng giao nhiều lần nữa", withdraws=True)
    got = tools(*chat(d), Route(tools=["permissions"]))["permissions"]
    assert got["permissions"] == [] and got["withdrawn"][0].permission.split
    assert single(d) == [[white(d)]]  # the limit itself was never taken back


# ---- property: compared with an independent check of what is possible

DAYS = [date(2026, 12, 29) + timedelta(days=i) for i in range(5)]


@settings(max_examples=150, deadline=None)
@given(
    shelf=st.integers(0, 12), need=st.integers(1, 12), other=st.integers(1, 9), black=st.integers(0, 9),
    ready=st.sampled_from(DAYS), batch=st.integers(1, 12), days=st.lists(st.sampled_from(DAYS), min_size=1, max_size=4, unique=True),
)
def test_planner_finds_a_compliant_schedule_whenever_one_exists(shelf, need, other, black, ready, batch, days):
    w = demo()
    s = w.shop
    s.stock["cotton-white-L"].available, s.stock["cotton-black-L"].available = shelf, black
    s.batches["lot1"].quantity, s.batches["lot1"].ready, s.batches["lot1"].source = batch, ready, "w"
    s.slots = [Courier(area="city", pickup=d, arrival=d, source="c") for d in days]
    c = Conversation(customer=Customer(id="x", name="x"))
    lines = [Line(id="B", product="cotton", color="black", size="L", unit="bộ", quantity=other), Line(id="W", product="cotton", color="white", size="L", unit="bộ", quantity=need)]
    c.revisions = [Revision(number=0, order=Order(lines=lines, area="city"), source="merchant")]
    c.conditions = [Condition(kind="single", lines=["W"])]
    w.chats["x"] = c
    whites = lambda d: shelf + (batch if ready <= d else 0) >= need  # noqa: E731
    possible = black >= other and any(whites(d) for d in days)
    good = [p for p in review(w, c).options if not broken(c, p)]
    assert bool(good) == possible
    for p in good:
        assert sum("W" in d.items for d in p.drops) == 1
        assert sum(d.items.get("W", 0) for d in p.drops) == need
        assert sum(d.items.get("B", 0) for d in p.drops) == other
    if good:
        assert review(w, c).options[0] in good
