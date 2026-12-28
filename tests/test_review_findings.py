"""Regressions from the independent review of 29847162. Offline only, no kit content.

Copy into tests/. Every test marked OPEN fails on 29847162. The guards must pass before and after.
Field and setting names below are proposals. If your local work already uses other names, change
the names here, never the behaviour being checked.
"""
import re

import httpx2
import pytest
from desk_mocks import Queue, Scripted, reading
from fastapi.testclient import TestClient
from test_desk import Shop, script, to_offer

from secondlook.commerce.engine import view as engine_view
from secondlook.desk.app import create_app
from secondlook.intelligence.provider import Claude


def sid(d):
    return d.http.cookies.get("second_look_desk")


def chat(d):
    w = d.desk.store.read(sid(d))
    return w, w.chats["tuan"]


def hear(d, text, **fields):
    """A customer message, read the way the test says, then the button the desk recommends."""
    n = len(chat(d)[1].messages)
    roles = ["other"] * len(re.findall(r"\d+(?:[.,]\d+)*", text))
    d.desk.gateway.provider = Queue(reading(text, n, roles=roles, **fields))
    d.post("customer", text=text)
    d.post("read")
    if d.c["pending"] and d.c["pending"]["held"]["kind"] not in ("accept", "refuse"):
        d.post("decide", decision="apply")


# ---- R1. Line-scoped terms (OPEN)


def test_line_scoped_single_delivery_is_enforced(tmp_path):
    """Black may arrive in parts. White must arrive together. No option may split white."""
    d = Shop(tmp_path / "x.sqlite")
    to_offer(d)
    white = next(x.id for x in chat(d)[1].order.lines if x.color == "white")
    hear(d, "Đồ đen giao mấy lần cũng được, còn đồ trắng phải đủ một lần", conditions=[{"kind": "single", "lines": [white]}])
    w, c = chat(d)
    options = engine_view(w, c)["review"].options
    good = [p for p in options if sum(white in t.items for t in p.drops) == 1]
    assert good and options[0] in good
    assert d.c["reply"]["kind"] != "offer" or sum(white in t.items for t in options[0].drops) == 1


# ---- R2. Withdrawn permission (OPEN)


def test_withdrawn_permission_is_not_active(tmp_path):
    d = Shop(tmp_path / "x.sqlite")
    d.send()
    hear(d, "Giao mấy lần cũng được em", permission={"split": True})
    hear(d, "Khoan, anh rút lại chuyện giao nhiều lần nha", withdraws=True)
    assert not any(p.split for p in chat(d)[1].permissions)


# ---- R3. Acceptance with something added


def final(tmp_path, text):
    d = Shop(tmp_path / "x.sqlite")
    to_offer(d)
    d.send()
    d.say(script()[4])
    d.post("decide", decision="accept")
    d.post("grant", pay="extra")
    d.send()
    hear(d, text, intent="confirm", offer="accept")  # the model misses the addition
    return d


def accept(d, **more):
    body = {"key": f"review-accept-{len(more)}", "expected": d.view["version"], "decision": "accept", **more}
    return d.http.post("/desk/api/chats/tuan/decide", json=body).status_code


@pytest.mark.parametrize("text", [  # OPEN
    "Ok em, nhưng giao buổi sáng thôi nha",
    "Ok chốt, mà đổi 2 cái trắng thành đen giúp anh",
    "Chốt nha, trừ 2 bộ trắng ra",
    "Ok em, tính anh 1 triệu 5 nha",
    "Ok em, anh trả sau 1 tháng nhé",
    "Ok, but swap two of the whites to black",
    "Sounds good, deliver to my warehouse instead",
    "Ok để anh hỏi vợ rồi chốt",
])
def test_added_terms_stop_the_first_tap(tmp_path, text):
    d = final(tmp_path, text)
    assert accept(d) == 409 and not d.order["can_confirm"]


@pytest.mark.parametrize("text", [  # OPEN. The current cue list refuses these for good.
    "Chốt em. Kịp là mừng rồi",
    "Yes please go ahead, only good things to say!",
])
def test_plain_yes_is_recoverable(tmp_path, text):
    d = final(tmp_path, text)
    assert accept(d) == 200 or accept(d, acknowledge=True) == 200


def test_guard_plain_yes_still_works(tmp_path):
    d = final(tmp_path, "Ok em, chốt vậy đi")
    assert accept(d) == 200 and d.order["can_confirm"]


@pytest.mark.parametrize("text", ["Ok nếu xưởng không trễ", "Chốt, với điều kiện hàng đẹp như hình"])
def test_guard_conditional_yes_stays_blocked(tmp_path, text):
    d = final(tmp_path, text)
    assert accept(d) == 409 and not d.order["can_confirm"]


# ---- R4. Interactive spending and origin (OPEN)


class Paid(Scripted):
    rates = (2, 10)


def test_fresh_sessions_share_one_lifetime_budget(tmp_path, monkeypatch):
    monkeypatch.setenv("SL_AI_LIFETIME_MICRO", "150000")
    app = create_app(str(tmp_path / "b.sqlite"), Paid(), session_limit=10**6, daily_limit=10**9)
    http = TestClient(app)
    codes = []
    for n in range(150):
        http.post("/desk/api/session?fresh=true")
        v = http.get("/desk/api/view", params={"chat": "tuan"}).json()["version"]
        v = http.post("/desk/api/chats/tuan/customer", json={"key": f"say-{n:06}", "expected": v, "text": "hello"}).json()["version"]
        codes.append(http.post("/desk/api/chats/tuan/read", json={"key": f"read-{n:06}", "expected": v}).status_code)
    assert 429 in codes


def test_foreign_origin_cannot_write(tmp_path):
    d = Shop(tmp_path / "x.sqlite")
    body = {"key": "foreign-0001", "expected": d.view["version"], "text": "x"}
    r = d.http.post("/desk/api/chats/tuan/customer", json=body, headers={"Origin": "https://other.example"})
    assert r.status_code == 403


# ---- R5. A failed live call must say why, and billed usage must settle (OPEN)


def failed(tmp_path, status, body):
    t = httpx2.MockTransport(lambda _: httpx2.Response(status, json=body, headers={"request-id": "req_review"}))
    d = Shop(tmp_path / "x.sqlite", Claude("claude-sonnet-5-6", "test-only", httpx2.Client(transport=t)))
    d.post("customer", text="chào em")
    r = d.http.post("/desk/api/chats/tuan/read", json={"key": "failed-read-1", "expected": d.view["version"]})
    return d, r.json()["code"]


def test_failure_causes_are_distinguishable(tmp_path):
    cases = [
        (400, "invalid_request_error", "Schema is too complex for compilation."),
        (401, "authentication_error", "invalid x-api-key"),
        (429, "rate_limit_error", "slow down"),
    ]
    seen = set()
    for n, (status, kind, message) in enumerate(cases):
        (tmp_path / str(n)).mkdir()
        seen.add(failed(tmp_path / str(n), status, {"type": "error", "error": {"type": kind, "message": message}})[1])
    assert len(seen) == 3


def test_billed_truncation_settles_real_usage(tmp_path):
    body = {"id": "msg_1", "type": "message", "role": "assistant", "model": "claude-sonnet-5-6", "stop_reason": "max_tokens", "stop_sequence": None, "content": [{"type": "text", "text": "{"}], "usage": {"input_tokens": 5000, "output_tokens": 6000}}
    d, _ = failed(tmp_path, 200, body)
    assert d.desk.q("SELECT cost,inputs,outputs FROM ai_usage") == [(70000, 5000, 6000)]
