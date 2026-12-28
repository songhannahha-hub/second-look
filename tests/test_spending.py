"""Money, failure causes, private records and cross-site writes. Mock providers only: nothing is sent."""

import json
import os
import sqlite3
import stat
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime

import httpx2
import pytest
from desk_mocks import Queue, Scripted, reading
from fastapi.testclient import TestClient
from test_desk import Shop

from secondlook.desk.app import create_app
from secondlook.intelligence import account, provider
from secondlook.intelligence.account import Account, Exceeded, shared
from secondlook.intelligence.api import create_app as ai_app
from secondlook.intelligence.provider import Claude, configured
from secondlook.intelligence.replay import Recorded, Recorder

KEY = "sk-test-never-a-real-key"


class PretendLive(Scripted):
    """Counts as live for accounting. It has no network code at all."""

    mode, rates = "live", (2, 10)


@pytest.fixture
def ledger(tmp_path, monkeypatch):
    monkeypatch.setenv("SL_AI_LEDGER", str(tmp_path / "account.sqlite"))
    return tmp_path / "account.sqlite"


def reads(app, n=60, fresh=False):
    """Read messages until the service refuses. Returns how many were allowed."""
    http = TestClient(app)
    http.post("/desk/api/session")
    for i in range(n):
        if fresh:
            http.post("/desk/api/session?fresh=true")
        v = http.get("/desk/api/view", params={"chat": "tuan"}).json()["version"]
        v = http.post("/desk/api/chats/tuan/customer", json={"key": f"say-{i:06}", "expected": v, "text": "hello"}).json()["version"]
        r = http.post("/desk/api/chats/tuan/read", json={"key": f"read-{i:06}", "expected": v})
        if r.status_code == 429:
            assert r.json()["code"] == "budget_exhausted"
            return i
        assert r.status_code == 200, r.text
    return n


def test_live_spending_uses_one_shared_record_with_strict_defaults(tmp_path, ledger):
    app = create_app(str(tmp_path / "a.sqlite"), PretendLive())
    s = app.state.desk.gateway.account.summary()
    assert app.state.desk.gateway.account.path == shared() == ledger
    assert (s["preview"]["limit"], s["evaluation"]["limit"], s["total"]["limit"]) == (1_000_000, 1_500_000, 2_500_000)


def test_sessions_days_restarts_and_the_older_service_share_the_limit(tmp_path, ledger, monkeypatch):
    monkeypatch.setenv("SL_AI_LIFETIME_MICRO", "150000")
    one = create_app(str(tmp_path / "a.sqlite"), PretendLive(), session_limit=10**9, daily_limit=10**9)
    used = reads(one, fresh=True)
    assert used > 5

    class Tomorrow(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2027, 6, 1, tzinfo=tz)

    monkeypatch.setattr(provider, "datetime", Tomorrow)
    # A new day, a new process, and even a new database.
    assert reads(create_app(str(tmp_path / "b.sqlite"), PretendLive(), session_limit=10**9, daily_limit=10**9)) == 0
    http = TestClient(ai_app(str(tmp_path / "c.sqlite"), PretendLive()))
    account = one.state.desk.gateway.account
    before = account.summary()["preview"]["spent"]
    assert http.get("/ai/budget").json()["account"]["preview"]["spent"] == before > 0
    sid = http.post("/ai/sessions").json()["session"]
    h = {"X-Session": sid}
    v = http.post("/ai/chats", headers=h, json={"key": "open-chat", "expected": 0, "chat": "x", "name": "X"}).json()["version"]
    v = http.post("/ai/messages", headers=h, json={"key": "say-hello", "expected": v, "chat": "x", "text": "hello"}).json()["version"]
    codes = []
    for i in range(60):
        r = http.post("/ai/jobs", headers=h, json={"key": f"read-hello-{i}", "expected": v, "chat": "x", "action": "reread"})
        codes.append(r.status_code)
    assert 429 in codes and account.summary()["preview"]["spent"] <= 150000


def test_preview_and_evaluation_have_separate_budgets_under_one_ceiling(tmp_path):
    limits = {"preview": 100, "evaluation": 200, "total": 250}
    a, b = (Account(tmp_path / "x.sqlite", p, limits) for p in ("preview", "evaluation"))
    a.reserve("m", "reader", 100)
    with pytest.raises(Exceeded):
        a.reserve("m", "reader", 1)
    n = b.reserve("m", "reader", 150)
    with pytest.raises(Exceeded):
        b.reserve("m", "reader", 1)  # its own budget has room, the ceiling doesn't
    b.settle(n, 40)
    assert b.summary()["available"] == 110 and b.summary()["evaluation"]["spent"] == 40


def test_parallel_reservations_never_exceed_the_limit(tmp_path):
    a = Account(tmp_path / "x.sqlite", "preview", {"preview": 1000, "total": 1000})

    def go(_):
        try:
            return a.reserve("m", "reader", 90)
        except Exceeded:
            return None

    with ThreadPoolExecutor(12) as pool:
        got = [x for x in pool.map(go, range(40)) if x]
    assert len(got) == 11 and a.summary()["total"]["held"] == 990


def test_a_refused_reservation_leaves_no_trace(tmp_path, ledger, monkeypatch):
    monkeypatch.setenv("SL_AI_LIFETIME_MICRO", "10")
    app = create_app(str(tmp_path / "a.sqlite"), PretendLive())
    assert reads(app, 1) == 0
    assert app.state.desk.q("SELECT count(*) FROM ai_usage")[0][0] == 0
    assert app.state.desk.gateway.account.summary()["total"]["held"] == 0


def test_budget_endpoint(tmp_path, ledger):
    d = Shop(tmp_path / "a.sqlite", PretendLive())
    b = d.http.get("/desk/api/budget").json()
    assert b["mode"] == "live" and b["account"]["available"] == 1_000_000
    assert d.view["ai"]["budget"] == {"left": 1_000_000, "limit": 1_000_000}
    assert TestClient(d.app).get("/desk/api/budget").status_code == 401
    off = Shop(tmp_path / "b.sqlite")
    assert off.http.get("/desk/api/budget").json()["mode"] == "recorded_example" and "budget" not in off.view["ai"]


# ---- a real client on a mocked transport


def reply(text="{}", stop="end_turn", model="claude-sonnet-5-6", **usage):
    return {"id": "msg_1", "type": "message", "role": "assistant", "model": model, "stop_reason": stop, "stop_sequence": None,
            "content": [{"type": "text", "text": text}] if text else [], "usage": {"input_tokens": 5000, "output_tokens": 700, **usage}}  # fmt: skip


def error(kind, message="no"):
    return {"type": "error", "error": {"type": kind, "message": message}}


def ask(tmp_path, answer, **options):
    seen = []

    def handler(request):
        seen.append(json.loads(request.content))
        if isinstance(answer, Exception):
            raise answer
        status, body = answer
        return httpx2.Response(status, json=body, headers={"request-id": "req_test"})

    p = Claude(options.pop("model", "claude-sonnet-5-6"), KEY, httpx2.Client(transport=httpx2.MockTransport(handler)), **options)
    d = Shop(tmp_path / "x.sqlite", p)
    d.desk.gateway.recorder = Recorder(tmp_path / "private")
    d.post("customer", text="chào em")
    r = d.http.post("/desk/api/chats/tuan/read", json={"key": "one-read-1", "expected": d.view["version"]})
    row = d.desk.q("SELECT u.cost,c.state,c.code,c.http,c.request_id,c.stop FROM ai_usage u JOIN ai_call c ON c.id=u.rowid")[0]
    return d, r, dict(zip(("cost", "state", "code", "http", "request_id", "stop"), row)), seen


@pytest.mark.parametrize("answer,code,state", [
    ((401, error("authentication_error")), "key_rejected", "not_billed"),
    ((403, error("permission_error")), "key_rejected", "not_billed"),
    ((400, error("invalid_request_error", "Your credit balance is too low")), "credit_exhausted", "not_billed"),
    ((402, error("billing_error")), "credit_exhausted", "not_billed"),
    ((400, error("invalid_request_error", "Schema is too complex for compilation.")), "schema_rejected", "not_billed"),
    ((400, error("invalid_request_error", "messages: too short")), "bad_request", "not_billed"),
    ((429, error("rate_limit_error")), "rate_limited", "not_billed"),
    ((529, error("overloaded_error")), "overloaded", "not_billed"),
    ((500, error("api_error")), "server_error", "held"),
    (httpx2.ReadTimeout("slow"), "timeout", "held"),
    (httpx2.ConnectError("down"), "connection_failed", "held"),
    ((200, reply(stop="max_tokens")), "output_limit", "settled"),
    ((200, reply(text="", stop="refusal")), "refused", "settled"),
    ((200, reply(model="claude-haiku-5-5")), "invalid_provider_response", "settled"),
    ((200, reply(text="{not json")), "invalid_output", "settled"),
])
def test_every_failure_has_its_own_cause_and_the_right_charge(tmp_path, answer, code, state):
    d, r, row, seen = ask(tmp_path, answer)
    assert r.json()["code"] == code == row["code"] and row["state"] == state and len(seen) == 1  # never retried
    if state == "settled":
        assert row["cost"] == 5000 * 2 + 700 * 10 and row["request_id"] == "req_test"
    elif state == "not_billed":
        assert row["cost"] == 0 and d.desk.gateway.account.summary()["total"]["held"] == 0
    else:
        assert row["cost"] > 60000 and d.desk.gateway.account.summary()["total"]["held"] == row["cost"]
    assert d.c["pending"] and "req_test" not in r.text  # technical details stay on the server
    saved = "".join(f.read_text() for f in (tmp_path / "private").iterdir())
    assert KEY not in saved and code in saved


def test_the_first_call_waits_long_enough_for_a_schema_to_compile(tmp_path):
    waits = []

    def handler(request):
        waits.append(request.extensions["timeout"]["read"])
        return httpx2.Response(200, json=reply(text="{}"))

    p = Claude("claude-sonnet-5-6", KEY, httpx2.Client(transport=httpx2.MockTransport(handler)))
    for schema in ({"a": 1}, {"a": 1}, {"b": 1}):
        p.generate("s", "d", schema)
    assert waits == [200.0, 60.0, 200.0]


def test_cache_reads_and_writes_are_priced_exactly_and_off_by_default(tmp_path):
    (tmp_path / "off").mkdir()
    _, _, _, seen = ask(tmp_path / "off", (200, reply()))
    assert isinstance(seen[0]["system"], str)
    body = reply(input_tokens=400, output_tokens=100, cache_creation_input_tokens=1000, cache_read_input_tokens=3000)
    _, _, row, seen = ask(tmp_path, (200, body), cache=True)
    assert seen[0]["system"][0]["cache_control"] == {"type": "ephemeral"}
    assert row["cost"] == 400 * 2 + 1000 * 2.5 + 3000 * 0.1 + 100 * 10


def test_each_role_can_use_its_own_model_and_price(tmp_path):
    _, _, row, seen = ask(tmp_path, (200, reply(model="claude-haiku-5-5")), models={"reader": "claude-haiku-5-5"})
    assert seen[0]["model"] == "claude-haiku-5-5" and row["cost"] == 5000 * 0.1 + 700 * 0.5


def test_routing_needs_every_price_confirmed(monkeypatch):
    for k, v in {"SL_AI_LIVE": "1", "ANTHROPIC_API_KEY": KEY, "SL_AI_MODEL": "claude-sonnet-5-6", "SL_AI_MODEL_WRITER": "claude-haiku-5-5", "SL_AI_CONFIRMED_PRICES": "claude-sonnet-5-6"}.items():
        monkeypatch.setenv(k, v)
    assert configured() is None
    monkeypatch.setenv("SL_AI_CONFIRMED_PRICES", "claude-sonnet-5-6,claude-haiku-5-5")
    p = configured()
    assert p.models["writer"] == "claude-haiku-5-5" and p.models["reader"] == "claude-sonnet-5-6" and p.mode == "live"
    monkeypatch.setenv("SL_AI_MODEL_READER", "none")
    assert configured() is None  # only the writer has a plain alternative


def test_the_writer_can_run_without_a_model(tmp_path):
    p = Claude("claude-sonnet-5-6", KEY, httpx2.Client(transport=httpx2.MockTransport(lambda _: pytest.fail("no call expected"))), models={"writer": "none"})
    d = Shop(tmp_path / "x.sqlite", p)
    r = d.reply()
    assert r["source"] == "template" and r["reason"] is None and "15 bộ" in r["text"]["vi"]


# ---- private records and replay


def test_a_recorded_run_replays_offline_with_the_same_result(tmp_path):
    text = "thêm 2 bộ đen nữa nha"

    def play(d):
        d.post("customer", text=text)
        d.post("read")
        return d.quantities(), d.reply()["text"]

    black = {"kind": "increase", "ids": ["a"], "quantity": 2}
    first = Shop(tmp_path / "one.sqlite")
    black["ids"] = [first.order["lines"][0]["id"]]
    first.desk.gateway.provider = Queue(reading(text, 1, roles=["operation"], operations=[black]))
    first.desk.gateway.recorder = Recorder(tmp_path / "run")
    want = play(first)
    calls = tmp_path / "run/calls.jsonl"
    rows = [json.loads(x) for x in calls.read_text().splitlines()]
    assert [r["role"] for r in rows] == ["reader", "writer"] and all({"raw", "usage", "latency_ms", "cost", "request"} <= set(r) for r in rows)
    assert stat.S_IMODE(os.stat(calls).st_mode) == 0o600
    again = Shop(tmp_path / "two.sqlite", Recorded(calls))
    assert play(again) == want and again.view["ai"]["mode"] == "replay"
    r = again.say("một tin chưa từng ghi", read=503)
    assert r["code"] == "not_recorded"


def test_replay_can_be_switched_on_for_the_preview_and_never_spends(tmp_path, monkeypatch):
    (tmp_path / "calls.jsonl").write_text("")
    monkeypatch.setenv("SL_AI_REPLAY", str(tmp_path / "calls.jsonl"))
    monkeypatch.setenv("SL_AI_LIVE", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", KEY)
    d = Shop(tmp_path / "x.sqlite")
    assert d.view["ai"]["mode"] == "replay"
    d.say("chào em", read=503)
    assert d.desk.q("SELECT sum(cost) FROM ai_usage")[0][0] == 0


# ---- another site's page


@pytest.mark.parametrize("headers,status", [
    ({}, 200),
    ({"Origin": "http://testserver"}, 200),
    ({"Origin": "https://other.example"}, 403),
    ({"Origin": "null"}, 403),
    ({"Origin": "http://testserver.other.example"}, 403),
    ({"Sec-Fetch-Site": "cross-site"}, 403),
    ({"Sec-Fetch-Site": "same-site"}, 403),
    ({"Sec-Fetch-Site": "same-origin"}, 200),
])
def test_only_the_desks_own_page_can_write(tmp_path, headers, status):
    d = Shop(tmp_path / "x.sqlite")
    before = d.view["version"]
    r = d.http.post("/desk/api/chats/tuan/customer", json={"key": "origin-0001", "expected": before, "text": "x"}, headers=headers)
    assert r.status_code == status and (d.view["version"] == before) == (status == 403)
    assert d.http.get("/desk/api/view", headers=headers).status_code == 200


def test_a_named_preview_address_is_allowed(tmp_path, monkeypatch):
    monkeypatch.setenv("SL_DESK_ORIGINS", "https://desk.preview.example")
    d = Shop(tmp_path / "x.sqlite")
    body = {"key": "origin-0002", "expected": d.view["version"], "text": "x"}
    assert d.http.post("/desk/api/chats/tuan/customer", json=body, headers={"Origin": "https://desk.preview.example"}).status_code == 200
    ai = TestClient(ai_app(str(tmp_path / "y.sqlite"), Scripted()))
    assert ai.post("/ai/sessions", headers={"Origin": "https://other.example"}).status_code == 403


def test_older_databases_gain_the_new_table(tmp_path):
    db = sqlite3.connect(tmp_path / "x.sqlite")
    db.execute("CREATE TABLE ai_usage(s TEXT,k TEXT,day TEXT,model TEXT,role TEXT,cost INTEGER,inputs INTEGER,outputs INTEGER)")
    db.commit()
    db.close()
    d = Shop(tmp_path / "x.sqlite", Scripted())
    d.say("hello")
    assert d.desk.q("SELECT count(*) FROM ai_call")[0][0] >= 1 and account.DEFAULTS["total"] < 8_830_000
