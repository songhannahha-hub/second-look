"""Development checks with explicit provider outputs, never language scores."""

import json
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from threading import Event

import httpx2
import pytest
from fastapi.testclient import TestClient
from test_commerce import Client, add, sat, slot, wed

from secondlook.commerce.commands import Command
from secondlook.intelligence.api import create_app
from secondlook.intelligence.provider import Claude, Failure, Usage
from secondlook.intelligence.reader import locate


class Fake:
    mode = "mock"
    model = "claude-sonnet-5-6"

    def __init__(self, *values):
        self.calls = []
        self.values = list(values)

    def generate(self, system, data, schema):
        self.calls.append((system, json.loads(data), schema))
        v = self.values.pop(0)
        if callable(v):
            v = v()
        return Usage(json.dumps(v, ensure_ascii=False), 200, 100)


class Desk:
    def __init__(self, path, provider, **options):
        self.api = TestClient(create_app(path, provider, **options))
        self.store = self.api.app.state.service.store
        self.sid = self.api.post("/ai/sessions").json()["session"]
        self.headers = {"X-Session": self.sid}
        self.chat = "order"
        self.command("open", customer={"id": "new", "name": "HiddenName"})

    @property
    def state(self):
        return self.store.read(self.sid)

    def command(self, kind, **fields):
        n = self.state.version
        return self.store.run(
            self.sid,
            Command(
                key="test" + str(n),
                expected=n,
                chat=self.chat,
                action={"kind": kind, **fields},
            ),
        )

    def start(self):
        self.command("customer", text="Requested sets")
        self.command(
            "interpret",
            reading={
                "intent": "request",
                "evidence": {"message": 0, "quote": "Requested sets"},
                "area": "city",
                "preferences": [{"topic": "timing", "value": "before Friday"}],
                "operations": [add("b", 7, "black"), add("w", 8, "white")],
            },
        )

    def job(self, key="job", action="respond", question=None):
        return self.api.post(
            "/ai/jobs",
            headers=self.headers,
            json={
                "key": key,
                "action": action,
                "expected": self.state.version,
                "chat": self.chat,
                "question": question,
            },
        )

    def ask(self, key, q):
        return self.job(key, "ask", q)

    def review(self, key="job"):
        return self.api.post(
            "/ai/review",
            headers=self.headers,
            json={
                "key": "review" + key,
                "proposal_key": key,
                "expected": self.state.version,
                "chat": self.chat,
            },
        )


def analysis(text, i=1, roles=None, spoken=None, **fields):
    return {
        "reading": {
            "evidence": {"quote": text, "message": i},
            "intent": "request",
            **fields,
        },
        "roles": roles or [],
        "spoken": spoken or [],
        "citations": [{"message": i, "quote": text}],
        "language": "vi",
        "address": "neutral",
        "tone": "neutral",
        "offer_response": "none",
        "answer_to": None,
        "clarification": "",
    }


def writer(*ids):
    return {"language": "vi", "opening": "thanks", "clauses": ids, "closing": "none"}


cases = json.loads(
    (Path(__file__).parents[1] / "audit/commerce/prototype.json").read_text()
)
readings = [
    {
        "operations": [{"kind": "scale", "ids": ["b"], "quantity": 2}],
        "spoken": [{"quote": "đôi", "role": "operation"}],
    },
    {
        "operations": [{"kind": "each_add", "ids": ["b", "w"], "quantity": 1}],
        "roles": ["operation"],
    },
    {
        "operations": [{"kind": "each_subtract", "ids": ["b", "w"], "quantity": 2}],
        "roles": ["operation"],
    },
    {"operations": [{"kind": "attributes", "ids": ["w"], "attributes": {"size": "M"}}]},
    {
        "operations": [{"kind": "per_group", "ids": ["b"], "quantity": 1, "factor": 4}],
        "roles": ["operation", "operation"],
    },
    {"intent": "report", "roles": ["past"]},
    {
        "intent": "report",
        "support": {"kind": "exchange", "quantity": 2},
        "preferences": [{"topic": "previous_order", "value": "last week"}],
        "roles": ["past"],
    },
    {
        "intent": "report",
        "preferences": [{"topic": "deferred", "value": "conditional transfer; wait"}],
        "unread": ["wait"],
        "roles": ["other"],
    },
    {"intent": "question", "questions": ["unit_price"], "roles": ["price"]},
    {"intent": "question", "questions": ["deposit"]},
    {"conditions": [{"kind": "after", "day": "2027-01-01"}]},
    {"intent": "question", "questions": ["customization", "price"]},
]


@pytest.mark.parametrize(
    "case,fields", list(zip(cases, readings, strict=True)), ids=[x[0] for x in cases]
)
def test_prototype(tmp_path, case, fields):
    code, text, expected = case
    f = Fake(analysis(text, **fields), writer())
    d = Desk(tmp_path / "db", f)
    d.start()
    d.command("customer", text=text)
    r = d.job()
    assert r.status_code == 200, r.text
    data = r.json()
    if code == "P08":
        assert not data["interpretation"]["valid"] and d.review().status_code == 409
        assert (
            data["interpretation"]["analysis"]["reading"]["preferences"][0]["topic"]
            == "deferred"
        )
    else:
        response = d.review()
        assert response.status_code == 200, response.text
    c = d.state.chats[d.chat]
    assert [line.quantity for line in c.order.lines] == expected
    assert [line.color for line in c.order.lines] == ["black", "white"]
    assert [line.size for line in c.order.lines] == ["L", "M" if code == "P04" else "L"]
    assert not c.cancel_requested and not c.confirmed
    if code == "P07":
        assert c.support[0].quantity == 2 and "reference" in data["reply"]["sources"]
    if code == "P09":
        assert all(v in data["reply"]["vi"] for v in ["105,000", "120,000"])
    if code in ("P10", "P12"):
        assert data["reply"]["private_checks"] and not any(
            ch.isdigit() for ch in data["reply"]["vi"]
        )
    if code == "P11":
        assert c.conditions[-1].kind == "after"
        assert (
            not c.preferences and c.readings[0].preferences[0].value == "before Friday"
        )


def answer(key="trial"):
    return {"text": "Review the option.", "sources": [key], "missing": []}


def test_dialogue(tmp_path):
    q = [
        "What if he switches the last two white sets to black?",
        "What about three instead?",
        "Would that change the price?",
        "Okay, draft that option for him.",
    ]
    route = {
        "tools": ["trial"],
        "trial": {
            "operations": [{"kind": "move", "ids": ["w"], "target": "b", "quantity": 2}]
        },
    }
    f = Fake(
        route,
        answer(),
        {"tools": ["trial"], "reference": 0, "replacement_quantity": 3},
        answer(),
        {"tools": ["trial"], "reference": 1},
        answer(),
        {"tools": ["trial"], "reference": 2, "draft": True},
        answer(),
        {"tools": ["trial"], "reference": 0},
    )
    d = Desk(tmp_path / "db", f)
    d.start()
    before = d.state
    for i, text in enumerate(q):
        r = d.ask(str(i), text)
        assert r.status_code == 200, r.text
        result = r.json()["private"]["results"]["trial"]
        assert [x["quantity"] for x in result["proposed"]["lines"]] == (
            [9, 6] if i == 0 else [10, 5]
        )
        assert (
            result["difference"] == 0
            and result["goods_after"] == 1575000
            and not result["shortages"]
        )
        assert [p["question"] for p in f.calls[i * 2][1]["prior"]] == q[:i]
    assert "10" in result["draft_vi"] and "5" in result["draft_vi"]
    assert d.state == before
    d.command("stock", sku="cotton-black-L", available=1, source="count")
    assert d.ask("later", "phương án kia").json()["code"] == "stale_trial"


def test_sdk(tmp_path):
    seen = []

    def handler(req):
        body = json.loads(req.content)
        seen.append(body)
        assert body["output_config"]["format"]["type"] == "json_schema"
        data = (
            analysis("Hello", 0, intent="question", questions=["other"])
            if len(seen) == 1
            else writer()
        )
        return httpx2.Response(
            200,
            json={
                "id": "msg_demo",
                "role": "assistant",
                "type": "message",
                "model": "claude-sonnet-5-6",
                "stop_reason": "end_turn",
                "stop_sequence": None,
                "content": [{"type": "text", "text": json.dumps(data)}],
                "usage": {"input_tokens": 40, "output_tokens": 10},
            },
        )

    p = Claude(
        "claude-sonnet-5-6",
        "offline-test",
        httpx2.Client(transport=httpx2.MockTransport(handler)),
    )
    d = Desk(tmp_path / "db", p)
    d.command("customer", text="Hello")
    r = d.job()
    assert r.status_code == 200, r.text
    assert r.json()["mode"] == "mock" and d.job().json() == r.json()
    assert d.job("t", "translate").json()["reply"] == r.json()["reply"]
    assert len(seen) == 2
    with closing(d.store.connect()) as db:
        assert db.execute("select sum(cost) from ai_usage").fetchone()[0] == 360


def test_timeout(tmp_path):
    def timeout(req):
        raise httpx2.ReadTimeout("test")

    d = Desk(
        tmp_path / "db",
        Claude(
            "claude-sonnet-5-6",
            "offline-test",
            httpx2.Client(transport=httpx2.MockTransport(timeout)),
        ),
    )
    d.command("customer", text="hello")
    assert d.job().json()["code"] == "timeout"
    assert d.state.chats[d.chat].pending == [0]


@pytest.mark.parametrize("limit", ["session_limit", "daily_limit"])
def test_budget(tmp_path, limit):
    f = Fake()
    d = Desk(tmp_path / "db", f, **{limit: 1})
    d.command("customer", text="Hello")
    assert d.job().status_code == 429 and not f.calls


def test_hidden(tmp_path):
    text = "Tôi hỏi giá"
    f = Fake(
        analysis(text, 12, intent="question", questions=["price", "shipping_fee"]),
        writer(),
    )
    d = Desk(tmp_path / "db", f)
    d.command("private", text="PrivateCosts")
    d.command("draft", text="Never overwrite")
    for i in range(12):
        msg = f"turn {i}"
        d.command("customer", text=msg)
        d.command(
            "interpret",
            reading={"evidence": {"message": i, "quote": msg}, "intent": "report"},
        )
    d.command("customer", text=text)
    r = d.job()
    assert r.status_code == 200, r.text
    assert len(f.calls[0][1]["history"]) == 13
    assert "stock" not in f.calls[0][1] and "slots" not in f.calls[0][1]
    assert not any(
        x in str(f.calls) for x in ["PrivateCosts", "Never overwrite", "HiddenName"]
    )
    assert len(r.json()["reply"]["sources"]) == 2
    assert d.state.chats[d.chat].draft == "Never overwrite"
    assert d.api.post("/v1/commands").status_code == 404


def test_unicode_and_authority(tmp_path):
    assert locate("🙂 " + unicodedata.normalize("NFD", "trắng"), "trắng") == (2, 9)
    with pytest.raises(Failure):
        locate("yes yes", "yes")
    f = Fake(
        analysis("wrong", 0),
        analysis("ok", 0, permission={"split": True}),
        writer("made_up_price"),
    )
    d = Desk(tmp_path / "db", f)
    d.command("customer", text="ok")
    assert d.job().json()["code"] == "invalid_evidence"
    assert d.job("b").json()["code"] == "unsupported_claim"
    assert not d.state.chats[d.chat].permissions


@pytest.mark.parametrize("cancel", [True, False])
def test_race(tmp_path, cancel):
    start, go = Event(), Event()

    def pause():
        start.set()
        go.wait(5)
        return analysis("hello", 0)

    d = Desk(tmp_path / "db", Fake(pause))
    d.command("customer", text="hello")
    with ThreadPoolExecutor(1) as pool:
        task = pool.submit(d.job, "job", "read")
        assert start.wait(5)
        if cancel:
            d.api.delete("/ai/jobs/job", headers=d.headers)
        else:
            d.command("customer", text="new")
        go.set()
        assert task.result().json()["code"] == ("cancelled" if cancel else "stale")


def test_distinct_products(tmp_path):
    d = Client(tmp_path / "db")
    d.buyer(
        "two products",
        intent="request",
        area="city",
        operations=[
            add("cotton", 10, "black"),
            add("linen", 3, "red", product="linen"),
        ],
    )
    d.send("courier", slots=[slot(wed)])
    d.send("offer", option=0, scope="full")
    assert d.accept()["can_confirm"]
    p = d.send("confirm")["conversation"]["confirmed"]["offer"]["plan"]
    assert p["holds"] == {"stock/cotton-black-L": 10, "stock/linen-red-L": 3}
    assert p["total"] == 1650000
    assert (
        d.send("stock", sku="linen-red-L", available=0, source="audit")["status"]
        == "needs_review"
    )


def test_catalog_economics(tmp_path):
    f = Fake(
        {"tools": ["catalog", "availability"]},
        answer("catalog"),
        {"tools": ["trial", "pricing"], "cover_shipping": True, "economics": "en"},
        answer(),
    )
    d = Desk(tmp_path / "db", f)
    d.start()
    d.command("workshop", batch="lot1", ready=sat, source="Workshop")
    d.command("courier", slots=[slot(wed), slot(sat)])
    before = d.state
    data = d.ask("navy", "Could we offer navy instead of white?").json()["private"][
        "results"
    ]
    assert not any("navy" in s for s in data["catalog"]["variants"])
    assert data["availability"]["cotton-blue-L"] >= 8
    trial = d.ask("earn", "How much would I earn if I pay both delivery fees?").json()[
        "private"
    ]["results"]["trial"]
    split = next(p for p in trial["plans"] if len(p["drops"]) == 2)
    assert (split["shop_shipping_cost"], split["revenue_less_shipping"]) == (
        60000,
        1515000,
    )
    assert trial["gross_margin"] is trial["profit"] is trial["cost_basis"] is None
    assert d.state == before


def test_limits_and_numeric_claim(tmp_path):
    f = Fake(
        {
            "tools": [
                "history",
                "catalog",
                "availability",
                "delivery",
                "trial",
                "pricing",
            ]
        },
        {"tools": ["refund"]},
        {"tools": ["order"]},
        {"tools": ["pricing"]},
        {"text": "Profit 9999999", "sources": ["pricing"], "missing": []},
    )
    d = Desk(tmp_path / "db", f)
    for i in range(3):
        assert d.ask(str(i), "question").json()["code"] == "invalid_output"
    assert d.ask("bad", "profit").json()["code"] == "unsupported_claim"


def test_offline(tmp_path, monkeypatch):
    monkeypatch.delenv("SL_AI_LIVE", raising=False)
    for enabled, mode in [(False, "offline"), (True, "model_unavailable")]:
        if enabled:
            monkeypatch.setenv("SL_AI_LIVE", "1")
            monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
        d = Desk(tmp_path / "db", None)
        assert d.ask("a", "Hi").json()["mode"] == mode


def test_privacy(tmp_path):
    f = Fake(
        {"tools": ["history"]},
        answer("history"),
        {"tools": ["history"]},
        answer("history"),
    )
    d = Desk(tmp_path / "db", f)
    d.command("customer", text="private A 0901234567")
    d.ask("one", "A only")
    assert "0901234567" not in str(f.calls)
    d.chat = "other"
    assert (
        d.api.post(
            "/ai/chats",
            headers=d.headers,
            json={
                "key": "new",
                "expected": d.state.version,
                "chat": d.chat,
                "name": "Other",
            },
        ).status_code
        == 200
    )
    d.ask("two", "this buyer")
    assert "private A" not in str(f.calls[2:]) and not f.calls[2][1]["prior"]


def test_contradiction(tmp_path):
    d = Desk(
        tmp_path / "db",
        Fake(
            analysis(
                "5",
                roles=["operation"],
                intent="question",
                operations=[add("x", 5, "black")],
            )
        ),
    )
    d.start()
    d.command("customer", text="5")
    assert not d.job(action="read").json()["interpretation"]["valid"]
    assert d.review().status_code == 409


def test_daily_shared_and_failure_hold(tmp_path):
    def outage():
        raise Failure("model_unavailable")

    f = Fake(outage)
    d = Desk(tmp_path / "db", f, daily_limit=152000)
    # A transport failure conservatively retains its reservation.
    assert d.ask("try", "question").json()["code"] == "model_unavailable"
    with closing(d.store.connect()) as db:
        hold = db.execute("select sum(cost) from ai_usage").fetchone()[0]
    second = Desk(tmp_path / "db", f, daily_limit=hold + 1)
    assert second.sid != d.sid
    assert second.ask("other", "question").status_code == 429 and len(f.calls) == 1


def test_development_runner(tmp_path, capsys):
    from experiments.intelligence_dev import run

    case = cases[5]
    f = Fake(
        analysis(case[1], **readings[5]),
        writer(),
        {"tools": ["history"]},
        answer("history"),
    )
    run(create_app(tmp_path / "db", f).state.service, [case], ["what changed?"])
    out = capsys.readouterr().out
    assert "quantity comparison only True" in out and "private 0" in out


def test_current_claims_and_rewrites(tmp_path):
    text = "Giao khi nào?"
    f = Fake(
        analysis(text, intent="question", questions=["delivery_date"]),
        writer(),
        writer("quantity"),
    )
    d = Desk(tmp_path / "db", f)
    d.start()
    d.command("workshop", batch="lot1", ready=sat, source="verified")
    d.command("courier", slots=[slot(sat)])
    d.command("customer", text=text)
    data = d.job().json()
    assert all(sat in data["reply"][lang] for lang in ("vi", "en"))
    assert "unconfirmed" in data["reply"]["en"]
    assert "quantity" not in d.job("short", "shorten").json()["reply"]["sources"]
    assert d.job("why", "explain").json()["reply"]["basis"]["question_messages"] == [1]
    d.command("stock", sku="cotton-black-L", available=1, source="audit")
    assert d.job("stale", "translate").json()["code"] == "no_current_reply"


def test_prior_evidence_is_private_and_scoped(tmp_path):
    f = Fake(
        {**analysis("ok", 0), "offer_response": "ambiguous"},
        {"tools": ["interpretation"]},
        answer("interpretation"),
    )
    d = Desk(tmp_path / "db", f)
    d.command("customer", text="ok")
    assert not d.job(action="read").json()["interpretation"]["valid"]
    r = d.ask("why", "Why did you think he agreed?").json()
    cite = r["private"]["results"]["interpretation"]["provisional"]
    assert cite["analysis"]["offer_response"] == "ambiguous"
    assert d.api.get("/ai/usage", headers=d.headers).json()["calls"] == 3
    assert d.review().status_code == 409 and d.state.chats[d.chat].pending == [0]
