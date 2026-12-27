from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient
from hypothesis import given
from hypothesis import strategies as st

from secondlook.commerce.api import create_app
from secondlook.commerce.changes import Blocked, apply
from secondlook.commerce.engine import view
from secondlook.commerce.models import Change, Courier, Line, Order, Workspace
from secondlook.commerce.shop import demo


def add(i, n, color, size="L", product="cotton"):
    return {
        "kind": "add",
        "ids": [i],
        "quantity": n,
        "attributes": {"product": product, "color": color, "size": size, "unit": "bộ"},
    }


def slot(day):
    return {"area": "city", "pickup": day, "arrival": day, "source": "Courier desk"}


wed = "2026-12-30"
sat = "2027-01-02"
mon = "2027-01-04"


class Client:
    def __init__(self, path):
        self.api = TestClient(create_app(path))
        self.session = self.api.post("/v1/sessions").json()["session"]
        self.headers = {"X-Session": self.session}
        self.version = 0
        self.chat = "tuan"
        self.open(self.chat)

    def open(self, i):
        self.chat = i
        self.send("open", customer={"id": i, "name": "Đặng Tuấn"})

    def get(self, path=None):
        return self.api.get(
            path or "/v1/chats/" + self.chat, headers=self.headers
        ).json()

    def post(self, cmd):
        return self.api.post("/v1/commands", headers=self.headers, json=cmd)

    def send(self, kind, fail=None, **kwargs):
        self.last = {
            "chat": self.chat,
            "expected": self.version,
            "key": str(self.version),
            "action": dict(kind=kind, **kwargs),
        }
        r = self.post(self.last)
        if fail:
            assert r.status_code == 409 and fail in r.text, r.text
            return
        assert r.status_code == 200, r.text
        self.version += 1
        return r.json()

    def buyer(self, text, **reading):
        r = self.send("customer", text=text)
        i = r["conversation"]["pending"][0]
        return self.send(
            "interpret", reading=dict(evidence={"message": i, "quote": text}, **reading)
        )

    def accept(self, text="Yes, those terms.", decision="accept", questions=None):
        r = self.send(
            "customer", text=text, reply_to_offer=self.get()["conversation"]["current"]
        )["conversation"]
        return self.send(
            "response",
            attested=True,
            response={
                "offer": r["current"],
                "decision": decision,
                "evidence": {"message": r["pending"][0], "quote": text},
            },
            questions=questions or [],
        )


@pytest.fixture
def desk(tmp_path):
    return Client(tmp_path / "shop.db")


def worked(d):
    out = []
    out.append(
        d.buyer(
            "em cho anh 5 bộ đen và 10 bộ trắng nhé",
            intent="request",
            operations=[add("b", 5, "black", None), add("w", 10, "white", None)],
            total=15,
        )
    )
    d.send("sent", text="5 bộ đen và 10 bộ trắng, tổng 15 bộ đúng không ạ?")
    out.append(
        d.buyer(
            "Ừ đúng rồi em, giao cho anh trước thứ Sáu được không?",
            intent="confirm",
            total=15,
            questions=["delivery_date"],
            conditions=[{"kind": "before", "day": "2027-01-01"}],
        )
    )
    out.append(
        d.buyer(
            "Thôi em đổi giúp anh 2 bộ trắng sang đen, tổng vẫn như cũ nhé. Size L hết nha em.",
            intent="request",
            operations=[
                {"kind": "move", "ids": ["w"], "target": "b", "quantity": 2},
                {"kind": "attributes", "ids": ["b", "w"], "attributes": {"size": "L"}},
            ],
            total=15,
        )
    )
    out.append(
        d.buyer(
            "Anh hỏi phí ship bao nhiêu mà em? Sao không trả lời anh vậy?",
            intent="question",
            questions=["shipping_fee"],
        )
    )
    out.append(
        d.buyer("Giao về 12 đường số 5, Quận 7 nha em.", intent="request", area="city")
    )
    d.send("workshop", batch="lot1", ready=sat, source="Workshop")
    out.append(d.send("courier", slots=[slot(wed), slot(sat)]))
    index = next(
        i for i, p in enumerate(out[-1]["review"]["options"]) if len(p["drops"]) == 2
    )
    d.send("offer", option=index, scope="schedule")
    d.accept(
        "Anh đồng ý giao 2 lần nhé, cho anh xin tổng tiền với.", questions=["total"]
    )
    d.send("grant", pay="extra")
    out.append(d.send("offer", option=index, scope="full"))
    d.send("confirm", fail="acceptance")
    assert d.accept("Ok em, chốt vậy đi.")["can_confirm"]
    out.append(d.send("confirm"))
    out.append(d.send("workshop", batch="lot1", ready=mon, source="Workshop update"))
    return out


def test_worked(desk):
    out = worked(desk)
    assert [x["quantity"] for x in out[0]["order"]["lines"]] == [5, 10]
    assert out[1]["conversation"]["permissions"] == []
    assert [x["quantity"] for x in out[2]["order"]["lines"]] == [7, 8]
    assert out[2]["review"]["shortages"] == {"cotton-white-L": 2}
    assert len(out[3]["conversation"]["questions"]) == 2
    assert out[4]["review"]["next_step"] == "verify_workshop"
    assert out[5]["review"]["next_step"] == "offer_alternative"
    assert all(not x["can_confirm"] for x in out)
    p = out[7]["conversation"]["confirmed"]["offer"]["plan"]
    assert [sum(x["items"].values()) for x in p["drops"]] == [13, 2]
    assert [x["day"] for x in p["drops"]] == [wed, sat]
    assert p["holds"]["batch/lot1"] == 2
    assert (p["goods"], p["shipping"], p["total"]) == (1575000, 30000, 1605000)
    assert out[8]["status"] == "needs_review"
    assert out[8]["conversation"]["confirmed"] == out[7]["conversation"]["confirmed"]
    desk.send("confirm", fail="acceptance")


def prepare(d, n=5, conditions=None):
    d.buyer(
        "Order",
        intent="request",
        operations=[add("a", n, "black")],
        area="city",
        conditions=conditions or [],
    )
    d.send("courier", slots=[slot(wed)])


def test_session(desk, tmp_path):
    d = desk
    d.send("draft", text="private draft")
    d.send("private", text="Internal")
    d.send("suggest", text="Proposal")
    d.buyer("Áo đỏ", intent="request", operations=[add("x", 4, "red")])
    d.send(
        "correct",
        correction={
            "reason": "count",
            "operations": [{"kind": "increase", "ids": ["x"], "quantity": 1}],
        },
    )
    r = d.get()
    assert len(r["conversation"]["messages"]) == 1
    assert r["conversation"]["revisions"][-1]["source"] == "merchant"
    assert d.send("undo")["order"]["lines"][0]["quantity"] == 4
    d.send("simulate", change={"operations": [{"kind": "remove", "ids": ["x"]}]})
    assert d.get()["order"]["lines"]
    d.buyer("Đổi màu", intent="question")
    d.open("two")
    assert d.get()["conversation"]["draft"] == ""
    for q in ("ao do", "doi mau", "dang tuan"):
        assert d.get("/v1/chats?q=" + q)["chats"]
    d.chat = "tuan"
    assert d.get()["conversation"]["draft"] == "private draft"
    other = Client(tmp_path / "shop.db")
    assert other.get()["conversation"]["messages"] == []
    assert not other.get("/v1/chats?q=ao do")["chats"]


def test_atomic(desk):
    d = desk
    prepare(d, 15)
    d.send("offer", scope="full", option=0)
    d.accept()
    cmd = {"expected": d.version, "chat": d.chat, "action": {"kind": "confirm"}}
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(d.post, [dict(cmd, key=k) for k in ("x", "y")]))
    assert sorted(r.status_code for r in results) == [200, 409]
    win = ("x", "y")[results[0].status_code != 200]
    assert d.post(dict(cmd, key=win)).status_code == 200
    assert len(d.get()["conversation"]["approvals"]) == 1
    d.version += 1
    d.open("second")
    r = d.buyer(
        "another",
        intent="request",
        operations=[add("a", 3, "black"), add("b", 3, "black")],
        area="city",
    )
    assert r["review"]["shortages"] == {"cotton-black-L": 1}
    assert not r["review"]["options"]


def test_po_and_grant(desk):
    d = desk
    prepare(d, conditions=[{"kind": "free_shipping"}])
    d.send("offer", scope="full", option=0, fail="CONDITION_OPEN")
    d.send("grant", pay="all")
    assert d.get()["review"]["options"][0]["shipping"] == 0
    d.send("signed_po", terms={"single": True, "lines": []}, text="No additional lines")
    d.send("offer", scope="full", option=0, fail="signed revision")


def test_refuse_and_stale(desk):
    d = desk
    prepare(d)
    d.send("offer", scope="full", option=0)
    assert not d.accept("No", decision="refuse")["can_confirm"]
    d.send("offer", scope="full", option=0)
    assert d.accept()["can_confirm"]
    d.send(
        "price",
        product="cotton",
        price={"retail": 100, "wholesale": 90, "threshold": 10},
        source="shop",
    )
    d.send("confirm", fail="acceptance")
    d.send("offer", scope="full", option=0)
    d.accept()
    d.send("confirm")
    assert (
        d.send("stock", sku="cotton-black-L", available=0, source="audit")["status"]
        == "needs_review"
    )


def test_pending(desk):
    d = desk
    prepare(d)
    d.send("offer", scope="full", option=0)
    d.send("sent", text="Invoice?")
    d.send("customer", text="yes")
    d.send(
        "response",
        attested=True,
        response={
            "offer": 0,
            "decision": "accept",
            "evidence": {"message": 3, "quote": "yes"},
        },
        fail="matching",
    )
    d.send("confirm", fail="pending")
    d.send(
        "interpret",
        reading={"evidence": {"message": 3, "quote": "yes"}, "intent": "unknown"},
        fail="Clarify",
    )
    assert d.get()["conversation"]["pending"]


@given(st.integers(1, 500), st.integers(1, 500))
def test_conservation(n, q):
    base = Order(lines=[Line(id="a", quantity=n, color="white")])
    change = Change(
        operations=[
            {
                "kind": "move",
                "ids": ["a"],
                "target": "b",
                "quantity": q,
                "attributes": {"color": "black"},
            }
        ]
    )
    if q > n:
        with pytest.raises(Blocked):
            apply(base, change)
    else:
        assert sum(x.quantity for x in apply(base, change).lines) == n
    assert base.lines[0].quantity == n


def test_arithmetic():
    o = Order(lines=[Line(id="x", quantity=60, unit="bộ")])
    for k, q, result in [("set", 12, 12), ("decrease", 15, 45), ("increase", 5, 65)]:
        assert (
            apply(o, Change(operations=[{"kind": k, "ids": ["x"], "quantity": q}]))
            .lines[0]
            .quantity
            == result
        )
    for change in [
        Change(total=59),
        Change(operations=[{"kind": "decrease", "ids": ["x"], "quantity": 61}]),
        Change(
            operations=[
                {"kind": "attributes", "ids": ["x"], "attributes": {"unit": "pair"}}
            ]
        ),
    ]:
        with pytest.raises(Blocked):
            apply(o, change)


def test_model_preview(desk):
    d = desk
    d.send("customer", text="1.200 bộ")
    p = {
        "expected": d.version,
        "chat": d.chat,
        "reading": {
            "evidence": {"message": 0, "quote": "1.200 bộ"},
            "intent": "request",
            "operations": [add("a", 200, "black")],
        },
        "numbers": [{"start": 0, "end": 5, "role": "operation"}],
    }

    def preview():
        return d.api.post("/v1/proposals", headers=d.headers, json=p)

    assert preview().status_code == 409
    p["reading"]["operations"][0]["quantity"] = 1200
    assert preview().json()["proposed"]["lines"][0]["quantity"] == 1200
    assert d.get()["order"]["lines"] == []
    p["numbers"] = []
    assert preview().status_code == 409


def test_full_consent_requires_response_link(desk):
    d = desk
    prepare(d)
    d.send("offer", scope="full", option=0)
    d.send("customer", text="Invoice yes")
    d.send(
        "response",
        attested=True,
        response={
            "offer": 0,
            "decision": "accept",
            "evidence": {"message": 2, "quote": "Invoice yes"},
        },
        fail="linked",
    )
    assert not d.get()["can_confirm"]


def test_confirmed_change(desk):
    d = desk
    prepare(d)
    d.send("offer", scope="full", option=0)
    d.accept()
    original = d.send("confirm")["conversation"]["confirmed"]

    def edit():
        return d.buyer(
            "two fewer",
            intent="request",
            operations=[{"kind": "decrease", "ids": ["a"], "quantity": 2}],
        )

    assert edit()["proposed_change"]
    assert d.send("reject_change")["order"] == original["offer"]["order"]
    assert edit()["conversation"]["confirmed"] == original
    d.send("offer", scope="full", option=0)
    d.accept()
    r = d.send("confirm")
    assert r["conversation"]["approvals"][0] == original
    assert r["conversation"]["confirmed"]["offer"]["plan"]["holds"] == {
        "stock/cotton-black-L": 3
    }


def test_conditional(desk):
    d = desk
    d.buyer(
        "Conditional",
        intent="request",
        operations=[add("a", 8, "white")],
        area="city",
        permission={
            "split": True,
            "requirements": [
                {"kind": "by", "day": "2027-01-01"},
                {"kind": "no_extra_fee"},
            ],
            "otherwise_cancel": True,
        },
    )
    d.send("courier", slots=[slot(wed), slot(sat)])
    assert d.get()["review"]["next_step"] == "verify_workshop"
    r = d.send("workshop", batch="lot1", ready=wed, source="workshop")
    assert r["review"]["next_step"] == "send_recap"
    assert len(r["review"]["options"][0]["drops"]) == 1
    r = d.send("workshop", batch="lot1", ready=sat, source="workshop")
    assert r["cancellation_fallback"] and not r["can_confirm"]
    d.send("private", text="approve anyway")
    assert not d.get()["can_confirm"]
    i = next(i for i, p in enumerate(r["review"]["options"]) if len(p["drops"]) == 2)
    d.send("offer", option=i, scope="full", fail="CONDITION_OPEN")
    d.send("signed_po", terms={"single": True}, text="Single delivery")
    assert all(len(p["drops"]) == 1 for p in d.get()["review"]["options"])
    d.buyer("split please", intent="request", permission={"split": True})
    assert any("PO owner" in x for x in d.get()["review"]["blockers"])
    r = d.send(
        "workshop", batch="lot1", ready=None, unavailable=True, source="workshop"
    )
    assert not r["review"]["options"]


def test_multiple_products_and_discount():
    from secondlook.commerce.models import Discount

    w = demo()
    w.shop.discount = Discount(minimum=1000000, amount=50000)
    w.shop.slots = [Courier(**slot(wed))]
    w = Workspace.model_validate_json(w.model_dump_json())
    c = w.chats["0"]
    c.pending = []
    o = apply(
        Order(area="city"),
        Change(
            operations=[
                add("a", 6, "black"),
                add("b", 4, "red"),
                add("c", 2, "blue", product="sport"),
            ]
        ),
    )
    from secondlook.commerce.models import Revision

    c.revisions.append(Revision(number=1, order=o, source="merchant"))
    p = view(w, c)["review"].options[0]
    assert p.goods == 1350000 and p.total == 1330000
    o = apply(
        o,
        Change(
            operations=[
                {
                    "kind": "attributes",
                    "ids": ["c"],
                    "attributes": {"product": "linen", "color": "red"},
                }
            ]
        ),
    )
    assert o.lines[-1].product == "linen" and o.lines[0].quantity == 6


def test_unknown_and_hypothetical(desk):
    d = desk
    r = d.buyer("Custom", intent="request", operations=[add("x", 5, "purple")])
    assert not r["can_confirm"] and r["order"]["lines"][0]["color"] == "purple"
    r = d.buyer(
        "What if",
        intent="hypothetical",
        operations=[{"kind": "set", "ids": ["x"], "quantity": 10}],
    )
    assert r["order"]["lines"][0]["quantity"] == 5
    assert r["conversation"]["simulations"][0]["order"]["lines"][0]["quantity"] == 10
    r = d.buyer("Short", intent="report", support={"kind": "shortage", "quantity": 3})
    assert r["order"]["lines"][0]["quantity"] == 5 and r["conversation"]["support"]


def test_fixture_preservation():
    import json
    from pathlib import Path

    base = Path(__file__).resolve().parents[1] / "audit/commerce"
    assert [c["id"] for c in json.loads((base / "product.json").read_text())] == [
        f"REG-{i:02}" for i in range(1, 33)
    ]
    assert len(json.loads((base / "cases.json").read_text())) == 25


def test_trial_and_out_of_order(desk):
    d = desk
    prepare(d)
    before = d.get()
    d.send(
        "simulate",
        change={"operations": [{"kind": "set", "ids": ["a"], "quantity": 12}]},
    )
    trial = d.get("/v1/chats/tuan/trials/0")
    assert trial["options"][0]["goods"] == 1260000
    assert d.get()["order"] == before["order"]
    stale = dict(d.last, key="late", action={"kind": "draft", "text": "late"})
    assert d.post(stale).status_code == 409
    assert d.post(dict(stale, key=d.last["key"])).status_code == 409
    assert d.get()["conversation"]["draft"] == ""


def test_unread_and_cancellation(desk):
    d = desk
    prepare(d)
    d.send("customer", text="Cancel please")
    d.send(
        "interpret",
        reading={
            "intent": "request",
            "evidence": {"message": 1, "quote": "Cancel please"},
            "operations": [{"kind": "set", "ids": ["a"], "quantity": 1}],
            "total": 4,
        },
        fail="Reconcile",
    )
    assert d.get()["order"]["lines"][0]["quantity"] == 5
    d.send(
        "interpret",
        reading={
            "intent": "cancel_request",
            "evidence": {"message": 1, "quote": "Cancel please"},
        },
    )
    assert d.get()["conversation"]["cancel_requested"]
    d.send("offer", scope="full", option=0, fail="cancellation")


def test_full_date_alternative_requires_new_acceptance(desk):
    d = desk
    prepare(d, conditions=[{"kind": "before", "day": wed}])
    assert d.get()["condition_status"][0]["status"] == "unmet"
    d.send("offer", scope="full", option=0)
    assert d.accept()["condition_status"][0]["status"] == "renegotiated"
    d.send("courier", slots=[slot(mon)])
    assert not d.get()["can_confirm"]
    d.send("offer", scope="full", option=0)
    d.send("customer", text="old", reply_to_offer=0, fail="Unmatched")
    assert not d.get()["can_confirm"]


def test_two_orders_race_for_the_same_units(desk):
    d = desk
    prepare(d, 15)
    d.send("offer", option=0, scope="full")
    assert d.accept()["can_confirm"]
    d.open("other")
    d.buyer(
        "second order",
        intent="request",
        area="city",
        operations=[add("b", 15, "black")],
    )
    d.send("offer", option=0, scope="full")
    assert d.accept()["can_confirm"]
    commands = [
        {
            "expected": d.version,
            "chat": chat,
            "key": chat,
            "action": {"kind": "confirm"},
        }
        for chat in ["tuan", "other"]
    ]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(d.post, commands))
    assert sorted(r.status_code for r in results) == [200, 409]
    loser = commands[0 if results[0].status_code == 409 else 1]
    current = d.get("/v1/chats/" + loser["chat"])
    assert current["review"]["shortages"] == {"cotton-black-L": 10}
    assert not current["can_confirm"]
    assert (
        d.post(dict(loser, expected=current["version"], key="retry")).status_code == 409
    )


def test_documented_replay(tmp_path):
    import json
    from pathlib import Path

    folder = Path(__file__).resolve().parents[1] / "docs/engine/examples"
    commands = json.loads((folder / "commands.json").read_text())
    expected = {
        row["version"]: row for row in json.loads((folder / "steps.json").read_text())
    }
    assert len(expected) == 9
    path = tmp_path / "replay.sqlite"
    client = TestClient(create_app(path))
    headers = {"X-Session": client.post("/v1/sessions").json()["session"]}
    for cmd in commands:
        response = client.post("/v1/commands", json=cmd, headers=headers)
        assert response.status_code == 200, response.text
        row = response.json()
        row.pop("conversation")
        if row["version"] in expected:
            assert row == expected.pop(row["version"])
    assert not expected
    # Restart with the same database. A stale appointment cannot recover approval.
    restarted = TestClient(create_app(path))
    final = restarted.get("/v1/chats/tuan", headers=headers).json()
    assert final["status"] == "needs_review"
    assert final["conversation"]["confirmed"]["offer"]["plan"]["total"] == 1605000
