"""The desk service and its HTTP surface. Offline: scripted or prepared providers only."""

import json
import re
import sqlite3
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from desk_mocks import Queue, Scripted, reading
from fastapi.testclient import TestClient

from secondlook.commerce.changes import Blocked, apply
from secondlook.commerce.models import Change, Line, Order
from secondlook.desk.app import create_app
from secondlook.desk.prepared import examples
from secondlook.desk.sample import built, people
from secondlook.desk.service import cues
from secondlook.intelligence.provider import Failure
from secondlook.intelligence.reader import locate

HIGH = {"session_limit": 10**9, "daily_limit": 10**9}


class Shop:
    """Talks to the desk the way the browser does."""

    def __init__(self, path, provider="auto", chat="tuan", **limits):
        self.app = create_app(str(path), provider, **(limits or HIGH))
        self.http = TestClient(self.app)
        self.desk = self.app.state.desk
        self.n, self.chat = 0, chat
        self.last = self.http.post("/desk/api/session").json()

    @property
    def view(self):
        return self.http.get("/desk/api/view", params={"chat": self.chat}).json()

    @property
    def c(self):
        return self.view["chat"]

    @property
    def order(self):
        return self.c["order"]

    def quantities(self):
        return [x["quantity"] for x in self.order["lines"]]

    def post(self, path, expect=200, version=None, key=None, **body):
        self.n += 1
        body = {"key": key or f"test-key-{self.n:04}", "expected": self.view["version"] if version is None else version, **body}
        r = self.http.post(f"/desk/api/chats/{self.chat}/{path}", json=body)
        assert r.status_code == expect, r.text
        return r.json()

    def say(self, text, read=200):
        self.post("customer", text=text)
        return self.post("read", expect=read)

    def reply(self):
        v = self.c["reply"]
        if v["kind"] == "none":
            v = self.post("reply")["chat"]["reply"]
        return v

    def send(self):
        r = self.reply()
        if r["kind"] == "offer":
            return self.post("offer", option=r["option"])
        return self.post("send", text=r["text"]["vi"])

    def act(self, kind, expect=200):
        return self.post("act", kind=kind, expect=expect)


@pytest.fixture
def shop(tmp_path):
    return Shop(tmp_path / "desk.sqlite")


def script(chat="tuan"):
    return [s["text"] for s in next(p for p in people() if p["id"] == chat)["script"]]


def to_offer(d):
    """Play the sample order up to exact dates."""
    s = script()
    d.send()
    for text in s[:4]:
        d.say(text)
        if d.c["pending"]:
            d.post("decide", decision="apply")
        d.send()
    d.post("workshop", batch="lot1", ready="2027-01-02")
    d.post("courier", area="city", days=["2026-12-30", "2027-01-02"])


def to_confirmed(d):
    to_offer(d)
    d.send()
    d.say(script()[4])
    d.post("decide", decision="accept")
    d.post("grant", pay="extra")
    d.send()
    d.say(script()[5])
    d.post("decide", decision="accept")
    d.act("confirm")


# ---- the whole order


def test_story_reaches_confirmation_and_reopens(shop):
    d = shop
    to_offer(d)
    assert d.quantities() == [7, 8] and d.order["next"] == "offer"
    first = d.order["options"][0]
    assert [(x["qty"], x["day"], x["late"]) for x in first["drops"]] == [(13, "2026-12-30", False), (2, "2027-01-02", True)]
    d.send()
    assert d.order["next"] == "wait"
    d.act("confirm", expect=409)
    d.say(script()[4])
    held = d.c["pending"]["held"]
    assert held["kind"] == "accept" and not d.order["can_confirm"]
    d.post("decide", decision="accept")
    assert d.order["next"] == "fee"
    d.post("grant", pay="extra")
    text = d.reply()["text"]["vi"]
    assert "735.000đ" in text and "840.000đ" in text and "Tổng 1.605.000đ" in text and "trễ hơn ngày anh cần" in text
    d.act("confirm", expect=409)
    d.send()
    d.say(script()[5])
    d.act("confirm", expect=409)
    d.post("decide", decision="accept")
    assert d.order["can_confirm"] and d.order["money"]["total"] == 1605000
    d.act("confirm")
    assert d.order["status"] == "confirmed"
    d.post("workshop", batch="lot1", ready="2027-01-04")
    assert d.order["status"] == "review" and not d.order["can_confirm"]
    assert d.order["agreed_total"] == 1605000 and d.order["money"]["total"] is None
    d.act("confirm", expect=409)


def test_state_survives_a_restart(tmp_path):
    d = Shop(tmp_path / "desk.sqlite")
    to_confirmed(d)
    before = d.view
    again = TestClient(create_app(str(tmp_path / "desk.sqlite"), "auto", **HIGH))
    again.cookies = d.http.cookies
    assert again.post("/desk/api/session").json()["version"] == before["version"]
    assert again.get("/desk/api/view?chat=tuan").json() == before


def test_the_next_step_agrees_with_the_engine(shop):
    """The panel says "confirm" exactly when the engine would allow it."""
    d = shop
    s = script()

    def agree():
        for row in d.view["inbox"]:
            o = d.http.get("/desk/api/view", params={"chat": row["id"]}).json()["chat"]["order"]
            assert (o["next"] == "confirm") == o["can_confirm"]
            assert o["can_confirm"] <= (o["left"] == 0)

    agree()
    to_offer(d)
    agree()
    d.send()
    d.say(s[4])
    agree()
    d.post("decide", decision="accept")
    d.post("grant", pay="none")
    assert d.order["money"]["shipping"] == 60000 and d.order["next"] == "recap"
    d.send()
    d.say(s[5])
    d.post("decide", decision="accept")
    agree()
    d.act("confirm")
    agree()


# ---- agreements


def test_a_thank_you_does_not_disturb_an_approval(shop):
    d = shop
    to_confirmed(d)
    d.post("customer", text="Cảm ơn em nhiều nha")
    assert d.order["next"] == "read" and d.order["status"] == "review"
    d.post("manual")
    assert d.order["status"] == "confirmed" and d.order["next"] == "done"


def test_a_change_after_confirming_needs_a_new_yes(shop):
    d = shop
    to_confirmed(d)
    d.say("Hay đổi luôn 2 bộ trắng còn lại sang đen cho kịp nha em")
    assert d.order["next"] == "change" and [x["to"] for x in d.order["pending_change"]] == [9, 6]
    d.act("accept_change")
    assert not d.order["can_confirm"]
    d.act("confirm", expect=409)
    d.act("reject_change")
    assert d.quantities() == [7, 8] and not d.order["can_confirm"]


def test_unrelated_shop_changes_leave_agreements_alone(shop):
    d = shop
    to_confirmed(d)
    d.chat = "linh"
    d.post("stock", sku="shorts-navy-L", available=1)
    d.post("courier", area="province", days=["2026-12-31", "2027-01-02"])
    d.chat = "tuan"
    assert d.order["status"] == "confirmed"
    d.post("stock", sku="cotton-white-L", available=3)
    assert d.order["status"] == "review"


def test_a_competing_confirmation_withdraws_the_offer(shop):
    d = shop
    d.chat = "emma"
    d.post("correct", line={"product": "polo", "color": "navy", "size": "L", "quantity": 5})
    d.post("courier", area="city", days=["2026-12-30"])
    d.post("send", text="Yes, we have it")
    d.post("answered", question=0)
    d.post("offer", option=d.order["options"][0]["key"])
    assert d.order["next"] == "wait"
    d.chat = "minh"
    d.post("offer", option=d.order["options"][0]["key"])
    d.post("customer", text="ok")
    d.post("decide", decision="accept")
    d.act("confirm")
    d.chat = "emma"
    assert d.order["next"] != "wait" and d.order["short"][0]["have"] == 4  # 34 on the shelf, 30 held


def test_consent_binds_to_the_offer_it_answered(shop):
    d = shop
    to_offer(d)
    key = d.reply()["option"]
    d.post("offer", option=key)
    d.post("send", text="Anh ơi cho em hỏi thêm chút")
    d.post("customer", text="Ok em, chốt vậy đi.")
    assert not d.c["pending"]["answers_offer"]
    d.post("decide", decision="accept", expect=409)
    d.post("offer", option="0" * 20, expect=409)


def test_accepting_with_a_new_condition_is_not_accepting(tmp_path):
    text = "Ok em nhưng phải freeship nha"
    d = Shop(tmp_path / "db", Queue(reading(text, 11, offer="accept", conditions=[{"kind": "free_shipping"}])))
    d.desk.gateway.provider, scripted = __import__("secondlook.desk.prepared", fromlist=["Prepared"]).Prepared(), d.desk.gateway.provider
    to_offer(d)
    d.send()
    d.desk.gateway.provider = scripted
    n = len([e for e in d.c["events"] if e["type"] == "message"])
    scripted.values = [reading(text, n, offer="accept", conditions=[{"kind": "free_shipping"}])]
    d.say(text)
    assert d.c["pending"]["held"]["kind"] == "terms"
    d.post("decide", decision="accept", expect=409)
    d.post("decide", decision="apply")
    assert d.order["next"] == "grant" and not d.order["can_confirm"]


def test_hand_checked_yes_warns_about_attached_terms(shop):
    d = shop
    to_offer(d)
    d.send()
    d.post("customer", text="ok nhưng chỉ khi miễn phí ship")
    r = d.post("decide", decision="accept", expect=409)
    assert r["code"] == "cue" and {c["en"] for c in r["cues"]} == {"a condition", "a demand about fees"}
    assert d.c["pending"]


# ---- the customer's conditions


def test_no_action_removes_a_condition(shop):
    d = shop
    d.chat = "linh"
    d.say("Chị chỉ lấy nếu freeship thôi nha em")
    assert d.order["next"] == "grant"
    d.post("offer", option=d.order["options"][0]["key"], expect=409)
    for path, body in [("act", {"kind": "undo"}), ("answered", {"question": 0}), ("grant", {"pay": "extra"}), ("correct", {"line": {"product": "cotton", "color": "black", "size": "M", "quantity": 1}})]:
        r = d.http.post(f"/desk/api/chats/linh/{path}", json={"key": f"try-{path}-00", "expected": d.view["version"], **body})
        assert r.status_code in (200, 409)
        assert d.order["conditions"][0]["kind"] == "free_shipping" and not d.order["can_confirm"]


def test_only_the_customer_can_drop_a_condition(shop):
    d = shop
    d.chat = "linh"
    d.say("Chị chỉ lấy nếu freeship thôi nha em")
    d.say("Thôi chị trả ship cũng được")
    held = d.c["pending"]["held"]
    assert held["kind"] == "terms" and d.order["conditions"]
    d.post("decide", decision="apply")
    assert d.order["conditions"] == [] and d.order["released"][0]["msg"] == 4


def test_a_requirement_the_engine_cannot_check(tmp_path):
    text = "Tổng không quá 500k nha em"
    d = Shop(tmp_path / "db", Queue(reading(text, 3, roles=["price"], conditions=[{"kind": "other", "text": "không quá 500k"}])), chat="linh")
    d.say(text)
    assert d.order["next"] == "vouch"
    d.post("offer", option=d.order["options"][0]["key"], expect=409)
    d.post("vouch", text="something else", expect=409)
    d.post("vouch", text="không quá 500k")
    d.post("send", text="Dạ phí ship tỉnh 45.000đ ạ")
    d.post("answered", question=0)
    key = d.order["options"][0]
    assert "không quá 500k" in key["text"]["vi"]
    d.post("offer", option=key["key"])
    assert not d.order["can_confirm"]
    d.post("customer", text="ok em")
    d.post("decide", decision="accept")
    assert d.order["can_confirm"]


def test_reader_cannot_paraphrase_a_requirement(tmp_path):
    text = "Giao sau 6 giờ tối nha"
    d = Shop(tmp_path / "db", Queue(reading(text, 1, roles=["other"], conditions=[{"kind": "other", "text": "giao buổi sáng"}])))
    assert d.say(text, read=409)["code"] == "invalid_evidence"
    assert d.c["pending"] and d.order["conditions"] == []


def test_waving_a_condition_through_leaves_a_record(shop):
    d = shop
    d.say("Chỉ lấy nếu giao trước thứ Năm", read=503)
    r = d.post("manual", expect=409)
    assert r["code"] == "cue"
    d.post("manual", conditions=[{"kind": "before", "day": "2026-12-31"}])
    assert d.order["conditions"][0]["day"] == "2026-12-31"
    d.say("Kịp không em, nếu không thì thôi", read=503)
    d.post("manual", acknowledge=True)
    note = d.c["events"][-1]
    assert note["kind"] == "read_by_you" and note["cues"]


@pytest.mark.parametrize("text,found", [
    ("chi lay neu freeship", {"condition", "fee"}), ("Giao trước thứ Sáu", {"deadline"}), ("ONLY if it arrives by Friday, otherwise cancel", {"condition", "deadline", "cancel"}),
    ("Đen M10 L15", set()), ("cảm ơn em", set()), ("giao 1 lần thôi", {"single"}),
])  # fmt: skip
def test_cues(text, found):
    assert set(cues(text)) == found


def test_signed_order_beats_a_chat_message(shop):
    d = shop
    d.chat = "minh"
    d.post("courier", area="city", days=["2026-12-30"])
    d.say("Hàng nào có sẵn em cứ giao trước cho anh nha, tách ra 2 lần cũng được")
    d.post("decide", decision="apply")
    assert d.order["next"] == "po"
    d.post("offer", option=d.order["options"][0]["key"], expect=409)
    d.post("document", text="Revised order")
    assert d.order["next"] != "po"


# ---- cancellation, after-sales, wrong readings


def test_cancelling_is_two_steps_and_frees_stock(shop):
    d = shop
    to_confirmed(d)
    d.post("cancel", accept=True, expect=409)
    d.say("Thôi em hủy đơn giúp anh nha")
    assert d.c["pending"]["held"]["kind"] == "cancel" and d.order["status"] != "cancelled"
    d.post("decide", decision="apply")
    assert d.order["next"] == "cancel"
    d.post("cancel", accept=True)
    assert d.order["status"] == "cancelled" and d.desk.store.read(d.http.cookies["second_look_desk"]).chats["tuan"].confirmed is None
    d.act("reopen")
    assert not d.order["can_confirm"]


def test_keeping_an_order_open_needs_a_fresh_yes(shop):
    d = shop
    to_confirmed(d)
    d.say("Thôi em hủy đơn giúp anh nha")
    d.post("decide", decision="apply")
    d.post("cancel", accept=False)
    assert d.order["status"] == "review" and not d.order["can_confirm"]


def test_dont_cancel_is_not_cancel(shop):
    d = shop
    d.say("Đừng hủy đơn nha em, anh vẫn lấy")
    assert d.c["pending"] is None and d.quantities() == [5, 10] and d.order["status"] == "draft"


def test_after_sales_stays_apart(shop):
    d = shop
    d.chat = "mai"
    assert d.order["next"] == "aftersales" and d.order["lines"] == []
    d.post("support", text="Handled")
    assert d.order["next"] == "empty"


def test_a_wrong_reading_returns_to_the_queue(shop):
    d = shop
    d.send()
    d.say(script()[0])
    d.say(script()[1])
    d.act("reject_reading")
    c = d.c
    assert d.quantities() == [5, 10] and c["pending"]["rejected"] and c["order"]["conditions"]
    d.post("manual", lines=[{"id": x["id"], "product": x["product"], "color": x["color"], "size": "L", "quantity": x["quantity"]} for x in c["order"]["lines"]])
    assert [x["size"] for x in d.order["lines"]] == ["L", "L"] and d.quantities() == [5, 10]


def test_rejecting_a_reading_restores_what_it_dropped(shop):
    d = shop
    d.chat = "linh"
    d.say("Chị chỉ lấy nếu freeship thôi nha em")
    d.say("Thôi chị trả ship cũng được")
    d.post("decide", decision="apply")
    d.act("reject_reading")
    assert d.order["conditions"][0]["kind"] == "free_shipping" and d.order["released"] == []


# ---- natural follow-ups


def test_a_later_message_explains_an_unclear_one(tmp_path):
    vague, clear = "Lấy thêm 4 cái kia nha", "Áo polo đen size L á em"
    d = Shop(tmp_path / "db", Queue(
        reading(vague, 1, roles=["other"], unclear=["product"], intent="unknown"),
        reading(clear, 3, operations=[{"kind": "add", "ids": ["p"], "quantity": 4, "attributes": {"product": "polo", "color": "black", "size": "L", "unit": "cái"}}], settles=[1])
        | {"carried": [{"message": 1, "roles": ["operation"]}]},
    ))  # fmt: skip
    d.say(vague)
    assert d.c["pending"]["held"]["kind"] == "unclear" and d.quantities() == [5, 10]
    d.send()
    d.post("customer", text=clear)
    assert next(r for r in d.order["requirements"] if r["id"] == "unresolved")
    d.post("read")
    assert d.quantities() == [5, 10, 4] and not any(r["id"] == "unresolved" for r in d.order["requirements"])


def test_an_unclear_message_blocks_confirmation_until_settled(tmp_path):
    d = Shop(tmp_path / "db", Queue(reading("như bữa nha, trước thứ Sáu", 3, unclear=["intent"], intent="unknown"), reading("alo", 4, intent="report")), chat="linh")
    d.say("như bữa nha, trước thứ Sáu")
    d.say("alo")
    assert [r["msg"] for r in d.order["requirements"] if r["id"] == "unresolved"] == [3]
    assert d.post("settle", message=3, expect=409)["code"] == "cue"
    d.post("settle", message=3, acknowledge=True)
    assert not any(r["id"] == "unresolved" for r in d.order["requirements"])


def test_carried_numbers_only_come_from_waiting_messages(tmp_path):
    text = "đúng rồi"
    d = Shop(tmp_path / "db", Queue(reading(text, 1, operations=[{"kind": "increase", "ids": ["m0-0"], "quantity": 5}], settles=[0]) | {"carried": [{"message": 0, "roles": ["operation", "other"]}]}))
    d.say(text)
    assert d.quantities() == [5, 10] and d.c["pending"]


def test_derived_quantities_wait_for_a_person(tmp_path):
    text = "bớt một phần tư số trắng"
    d = Shop(tmp_path / "db", Queue(reading("lấy 8 trắng thôi", 1, roles=["operation"], operations=[{"kind": "set", "ids": ["m0-1"], "quantity": 8}]), reading(text, 2, operations=[{"kind": "decrease", "ids": ["m0-1"], "quantity": 2}])))
    d.say("lấy 8 trắng thôi")
    d.say(text)
    held = d.c["pending"]["held"]
    assert held["kind"] == "derived" and [(x["from"], x["to"]) for x in held["changes"]] == [(8, 6)] and d.quantities() == [5, 8]
    d.post("decide", decision="apply")
    assert d.quantities() == [5, 6]


def test_repeat_lines_in_another_colour():
    o = Order(lines=[Line(id=i, product="tee", color="black", size=z, unit="cái", quantity=n) for i, z, n in (("a", "M", 10), ("b", "L", 15))])
    copy = {"kind": "copy", "ids": ["a", "b"], "attributes": {"color": "white"}}
    out = apply(o, Change(operations=[copy]))
    assert [(x.color, x.size, x.quantity) for x in out.lines] == [("black", "M", 10), ("black", "L", 15), ("white", "M", 10), ("white", "L", 15)]
    for bad in ({**copy, "quantity": 3}, {**copy, "attributes": {}}, {**copy, "ids": ["z"]}, {**copy, "attributes": {"color": "black"}}):
        with pytest.raises(Blocked):
            apply(o, Change(operations=[bad]))
    with pytest.raises(Blocked):
        apply(out, Change(operations=[copy]))


def test_reply_follows_the_language_they_switch_to(tmp_path):
    d = Shop(tmp_path / "db", Queue(reading("How much is shipping?", 1, language="en", intent="question", questions=["shipping_fee"], translation="Phí ship bao nhiêu?")))
    d.say("How much is shipping?")
    assert d.c["voice"]["language"] == "en" and d.c["events"][-1]["tr"] == "Phí ship bao nhiêu?"
    assert "30,000đ" in d.reply()["text"]["en"]


# ---- drafts, races, stale work


def test_typing_never_invalidates_a_reading(tmp_path):
    started, go = Event(), Event()

    def slow():
        started.set()
        go.wait(5)
        return reading("lấy 7 đen", 1, roles=["operation"], operations=[{"kind": "set", "ids": ["m0-0"], "quantity": 7}])

    d = Shop(tmp_path / "db", Queue(slow))
    d.post("customer", text="lấy 7 đen")
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(d.post, "read")
        assert started.wait(5)
        for n in range(3):
            assert d.http.put("/desk/api/chats/tuan/draft", json={"text": f"đang gõ {n}", "revision": n}).status_code == 200
        go.set()
        assert job.result()["applied"]
    assert d.quantities() == [7, 10] and d.c["draft"]["text"] == "đang gõ 2"


def test_drafts_conflict_instead_of_overwriting(shop):
    put = lambda t, r: shop.http.put("/desk/api/chats/tuan/draft", json={"text": t, "revision": r})  # noqa: E731
    assert put("một", 0).json()["revision"] == 1
    assert put("hai", 0).status_code == 409 and shop.c["draft"]["text"] == "một"
    assert put("một", 0).status_code == 200  # the same text again is not a conflict
    shop.post("send", text="một")
    assert shop.c["draft"]["text"] == ""


@pytest.mark.parametrize("cancel", [True, False])
def test_late_results_are_dropped(tmp_path, cancel):
    started, go = Event(), Event()

    def slow():
        started.set()
        go.wait(5)
        return reading("lấy 7 đen", 1, roles=["operation"], operations=[{"kind": "set", "ids": ["m0-0"], "quantity": 7}])

    d = Shop(tmp_path / "db", Queue(slow))
    d.post("customer", text="lấy 7 đen")
    v = d.view["version"]
    with ThreadPoolExecutor(1) as pool:
        job = pool.submit(d.http.post, "/desk/api/chats/tuan/read", json={"key": "slow-reading", "expected": v})
        assert started.wait(5)
        if cancel:
            d.http.delete("/desk/api/jobs/slow-reading")
        else:
            d.post("correct", line={"product": "polo", "color": "navy", "size": "L", "quantity": 1})
        go.set()
        assert job.result().json()["code"] == ("cancelled" if cancel else "stale")
    assert d.quantities()[:2] == [5, 10] and d.c["pending"]


def test_replays_and_stale_writes(shop):
    d = shop
    v = d.view["version"]
    line = {"product": "polo", "color": "navy", "size": "L", "quantity": 2}
    d.post("correct", key="same-key-1", version=v, line=line)
    assert d.post("correct", version=v, line=line, expect=409)["code"] == "stale"
    assert d.quantities() == [5, 10, 2]


def test_two_confirmations_make_one_approval(shop):
    d = shop
    to_offer(d)
    d.send()
    d.say(script()[4])
    d.post("decide", decision="accept")
    d.post("grant", pay="extra")
    d.send()
    d.say(script()[5])
    d.post("decide", decision="accept")
    v = d.view["version"]
    go = lambda k: d.http.post("/desk/api/chats/tuan/act", json={"key": k, "expected": v, "kind": "confirm"}).status_code  # noqa: E731
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(go, ["confirm-one", "confirm-two"])) == [200, 409]


def test_suggestions_never_outlive_their_facts(shop):
    d = shop
    d.send()
    d.say(script()[0])
    text = d.reply()["text"]["vi"]
    d.post("correct", line={"product": "polo", "color": "navy", "size": "L", "quantity": 2})
    assert d.c["reply"]["kind"] == "none"
    d.post("send", text=text)
    assert any(q["id"] == "question" for q in d.order["requirements"])  # old text answers nothing


# ---- failures


@pytest.mark.parametrize("code,status", [("timeout", 503), ("model_unavailable", 503), ("budget_exhausted", 429)])
def test_provider_failures_change_nothing(tmp_path, code, status):
    def fail():
        raise Failure(code)

    d = Shop(tmp_path / "db", Queue(fail, fail))
    assert d.say("lấy 7 đen", read=status)["code"] == code
    assert d.quantities() == [5, 10] and d.c["pending"]["held"] is None
    d.post("manual", questions=["shipping_fee"])
    r = d.reply()
    assert "30.000đ" in r["text"]["vi"]


def test_unsupported_model_claims_fall_back_to_checked_wording(tmp_path):
    d = Shop(tmp_path / "db", Queue(reading("INVENT", 1, intent="question", questions=["price"])))
    d.say("INVENT")
    r = d.reply()
    assert r["source"] == "template" and r["reason"] == "unsupported_claim" and "105.000đ" in r["text"]["vi"]


def test_budget_stops_calls_before_they_are_made(tmp_path):
    p = Queue(reading("x", 1))
    d = Shop(tmp_path / "db", p, session_limit=10, daily_limit=10)
    assert d.say("x", read=429)["code"] == "budget_exhausted" and not p.calls


def test_offline_without_examples_says_so(tmp_path, monkeypatch):
    monkeypatch.setenv("SL_AI_LIVE", "1")
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    d = Shop(tmp_path / "db")
    assert d.view["ai"] == {"mode": "model_unavailable", "model": None}
    assert d.say(script()[0], read=503)["code"] == "model_unavailable"
    assert d.reply()["kind"] in ("reply", "none")


# ---- private help


def test_private_help_never_touches_the_order(tmp_path):
    p = Queue({"tools": ["pricing"], "sums": [{"op": "percent", "left": "goods", "right": 30}]}, {"text": "Cọc 472500", "sources": ["sums"], "missing": []})
    d = Shop(tmp_path / "db", p)
    before = d.view
    line = d.order["lines"][1]["id"]
    d.post("trial", line=line, quantity=2, color="black")
    d.post("trial", line=line, quantity=99, color="black", expect=409)
    d.post("ask", question="open")
    d.post("ask", question="Cọc 30% là bao nhiêu?")
    after = d.view
    assert after["version"] == before["version"] and after["chat"]["order"] == before["chat"]["order"]
    assert after["chat"]["events"] == before["chat"]["events"]
    cards = after["chat"]["private"]
    assert [x["to"] for x in cards[0]["a"]["trial"]["diffs"]] == [7, 8] and cards[2]["a"]["text"]["vi"] == "Cọc 472.500"
    assert not any("Cọc" in str(x) for x in p.calls if "clauses" in x)


def test_arithmetic_must_rest_on_a_known_figure(tmp_path):
    p = Queue({"tools": ["pricing"], "sums": [{"op": "subtract", "left": "goods", "right": 777000}]})
    d = Shop(tmp_path / "db", p)
    assert d.post("ask", question="Nếu cọc 500k thì còn bao nhiêu?", expect=409)["code"] == "unsupported_claim"


def test_private_text_never_reaches_reader_or_writer(tmp_path):
    p = Queue({"tools": ["history"]}, {"text": "ok", "sources": ["history"], "missing": []}, reading("giá sao em", 1, intent="question", questions=["price"]))
    d = Shop(tmp_path / "db", p)
    d.http.put("/desk/api/chats/tuan/draft", json={"text": "NHÁP BÍ MẬT", "revision": 0})
    d.post("ask", question="KHÁCH NÀY SAO")
    d.say("giá sao em")
    d.reply()
    customer_side = json.dumps([c for c in p.calls if "history" in c or "clauses" in c], ensure_ascii=False)
    assert "KHÁCH NÀY SAO" not in customer_side and "NHÁP BÍ MẬT" not in customer_side and "Bảng" not in customer_side
    assert "Anh Tuấn" not in json.dumps(p.calls, ensure_ascii=False)


# ---- the HTTP surface


def test_browser_cannot_supply_authority(shop):
    d = shop
    v = d.view["version"]
    for path, extra in [
        ("offer", {"option": "0" * 20, "wording": "Tổng 1đ"}), ("correct", {"line": {"product": "polo", "color": "navy", "size": "L", "quantity": 1, "price": 1}}),
        ("grant", {"pay": "discount"}), ("act", {"kind": "price"}), ("send", {"text": "x", "answers": [0]}), ("decide", {"decision": "confirm"}),
    ]:  # fmt: skip
        r = d.http.post(f"/desk/api/chats/tuan/{path}", json={"key": "attack-0001", "expected": v, **extra})
        assert r.status_code == 422, path
    assert d.http.post("/v1/commands", json={}).status_code == 404
    assert d.view["version"] == v


def test_sessions_are_separate_and_closed(tmp_path):
    app = create_app(str(tmp_path / "db"), "auto", **HIGH)
    a, b = TestClient(app), TestClient(app)
    assert a.get("/desk/api/view").status_code == 401
    r = a.post("/desk/api/session")
    assert "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
    b.post("/desk/api/session")
    a.post("/desk/api/chats/tuan/customer", json={"key": "only-in-a-1", "expected": r.json()["version"], "text": "riêng của A"})
    assert not b.get("/desk/api/search", params={"q": "riêng của A"}).json()["hits"]
    assert a.cookies["second_look_desk"] not in r.text
    bad = TestClient(app, base_url="http://evil.example")
    assert bad.get("/desk/api/view").status_code == 400
    # Desk tables never hold the raw session value.
    db = sqlite3.connect(tmp_path / "db")
    token = a.cookies["second_look_desk"]
    for t in ("desk_chat", "desk_text", "desk_reply", "desk_heard", "ai_jobs", "ai_usage"):
        assert token not in str(db.execute(f"SELECT * FROM {t}").fetchall())


def test_page_is_served_without_outside_hosts(shop):
    r = shop.http.get("/desk/")
    assert r.status_code == 200 and "default-src 'self'" in r.headers["content-security-policy"]
    assert not re.findall(r"https?://(?!www\.w3\.org)", r.text)


def test_search_folds_accents_everywhere(shop):
    hits = lambda q: {h["id"] for h in shop.http.get("/desk/api/search", params={"q": q}).json()["hits"]}  # noqa: E731
    assert hits("Ánh") == hits("anh") >= {"tuan", "duy", "minh"}
    assert hits("DA NANG") == hits("đà nẵng") == {"linh"}
    assert hits("beige sets") == {"linh"} and hits("") == hits("zzz") == set()


def test_new_and_pasted_conversations(shop):
    d = shop
    v = {"customer": "chị", "shop": "em", "language": "vi"}
    past = [{"author": "customer", "text": "Lấy chị 4 bộ {đen} size M nha"}, {"author": "merchant", "text": "Dạ chị nhận ở đâu ạ?"}, {"author": "customer", "text": "Quận 3"}]
    r = d.http.post("/desk/api/chats", json={"key": "paste-000001", "expected": d.view["version"], "name": "Chị Hoa", "voice": v, "messages": past}).json()
    d.chat = r["chat"]["id"]
    assert d.c["pending"]["count"] == 2 and d.order["lines"] == []
    d.post("manual", lines=[{"product": "cotton", "color": "black", "size": "M", "quantity": 4}])
    d.post("manual", area="city")
    assert d.quantities() == [4] and d.order["next"] == "courier" and d.c["pending"] is None


# ---- the prepared examples


def test_every_prepared_example_is_readable(tmp_path):
    """Each hand-written reading passes the live reader's own checks on the order it was written for."""
    held = {}
    for p in people():
        for s in [*p["script"], *p["extras"]]:
            d = Shop(tmp_path / f"{p['id']}{len(held)}", chat=p["id"])
            d.say(s["text"])
            c = d.c
            held[s["text"]] = c["pending"]["held"]["kind"] if c["pending"] else None
            assert c["events"][-1].get("tr") or c["pending"] is None
    assert held["Chị chỉ lấy nếu freeship thôi nha em"] is None
    assert held["Giao về 12 đường số 5, Quận 7 nha em."] == "masked"
    assert len(examples()) > 45 and all(built()[1].values())


def test_evidence_after_masked_text():
    text = "Giao về 12 đường số 5, Quận 7 nha em, gọi 0901234567 trước"
    a, b = locate(text, "Quận 7")
    assert text[a:b] == "Quận 7"
    a, b = locate(text, "trước")
    assert text[a:b] == "trước"
    for q in ("[address]", "0901234567", "12 đường"):
        with pytest.raises(Failure):
            locate(text, q)


def test_speed_of_a_view(shop):
    t = time.perf_counter()
    for _ in range(10):
        shop.view
    assert (time.perf_counter() - t) / 10 < 0.5


def test_scripted_provider_is_labelled_mock():
    assert Scripted.mode == "mock"


# ---- the live request shape, checked with a mocked transport


def limits(schema):
    optional = unions = 0
    banned = set()

    def walk(x):
        nonlocal optional, unions
        if isinstance(x, dict):
            if isinstance(x.get("properties"), dict):
                optional += len(set(x["properties"]) - set(x.get("required", [])))
                assert x["additionalProperties"] is False
            unions += "anyOf" in x or isinstance(x.get("type"), list)
            banned.update(k for k in x if k in ("minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "maxItems", "oneOf", "default"))
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(schema)
    return optional, unions, banned


def test_schemas_fit_the_documented_limits():
    from secondlook.intelligence.assistant import Answer, Route
    from secondlook.intelligence.provider import wire_schema
    from secondlook.intelligence.reader import Analysis
    from secondlook.intelligence.writer import Composition

    for model in (Analysis, Composition, Route, Answer):
        optional, unions, banned = limits(wire_schema(model))
        assert optional <= 24 and unions <= 16 and not banned, (model.__name__, optional, unions, banned)


@pytest.mark.parametrize("stop,ok", [("end_turn", True), ("max_tokens", False)])
def test_thinking_blocks_are_ignored_and_never_kept(tmp_path, stop, ok):
    import httpx2

    from secondlook.intelligence.provider import Claude

    text, seen = "alo em", []
    full = reading(text, 1, intent="report")
    full["reading"] |= {"operations": [], "total": None, "permission": None, "support": None, "area": None, "released": [], "withdraws": False, "unresolved": False, "settles": [], "questions": [], "preferences": [], "conditions": [], "unread": []}
    full |= {"carried": []}

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        content = [{"type": "thinking", "thinking": "PRIVATE THOUGHT", "signature": "s"}, {"type": "text", "text": json.dumps(full, ensure_ascii=False)}]
        return httpx2.Response(200, json={"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-6", "stop_reason": stop, "stop_sequence": None, "content": content, "usage": {"input_tokens": 900, "output_tokens": 400}})

    d = Shop(tmp_path / "db", Claude("claude-sonnet-5-6", "offline-test", httpx2.Client(transport=httpx2.MockTransport(handler))))
    r = d.say(text, read=200 if ok else 409)
    assert (r.get("applied") is True) if ok else r["code"] == "output_limit"
    assert seen[0]["output_config"]["effort"] == "low" and "thinking" not in seen[0] and seen[0]["max_tokens"] >= 4000
    assert not {"temperature", "top_p", "top_k", "tool_choice"} & seen[0].keys()
    assert "PRIVATE THOUGHT" not in "".join(map(str, sqlite3.connect(tmp_path / "db").iterdump()))
