"""General merchant safety regressions. No development kit required."""
from test_desk import Shop, to_offer
from desk_mocks import Queue, reading


def test_repeat_draft_does_not_advance_version(tmp_path):
    d = Shop(tmp_path/"shop")
    def save(text, revision):
        return d.http.put("/desk/api/chats/tuan/draft",json={"text":text,"revision":revision})
    first = save("Chờ chút",0).json()
    assert save("Chờ chút",0).json()==first
    assert save("Thêm ghi chú",first["revision"]).status_code==200


def test_unknown_variant_cannot_be_offered(tmp_path):
    d=Shop(tmp_path/"shop")
    d.post("trial",line=d.order["lines"][0]["id"],quantity=2,color="turquoise")
    card=d.c["private"][-1]["a"]
    assert card["trial"]["ask"] is None
    assert "on the shelf" not in str(card)


def test_calculator_to_natural_language(tmp_path):
    provider=Queue({"tools":["trial"],"reference":0,"replacement_quantity":3},
                   {"text":"Review the changed option.","sources":["trial"],"missing":[]})
    d=Shop(tmp_path/"shop",provider)
    d.post("trial",line=d.order["lines"][1]["id"],quantity=2,color="black")
    d.post("ask",question="What about three instead?")
    assert [x["quantity"] for x in d.c["private"][-1]["a"]["proposed"]]==[8,7]
    assert d.quantities()==[5,10]


def test_cannot_flip_refusal_into_acceptance(tmp_path):
    d=Shop(tmp_path/"shop")
    to_offer(d)
    d.send()
    n=len([e for e in d.c["events"] if e["type"]=="message"])
    d.desk.gateway.provider=Queue(reading("No thanks",n,offer="refuse",intent="report"))
    d.say("No thanks")
    assert d.c["pending"]["held"]["kind"]=="refuse"
    d.post("decide",decision="accept",acknowledge=True,expect=409)
    assert not d.order["can_confirm"]


def test_smoke_guard(monkeypatch):
    from types import SimpleNamespace
    import pytest
    from evaluation.run import preflight, selected

    rows = [{"id": str(i)} for i in range(5)]
    for ids in ["0,0", "3,6", ""]:
        with pytest.raises(SystemExit):
            selected(rows, ids)
    args = SimpleNamespace(only="4,2,1,3,0", cap_usd=1.50, model="claude-sonnet-5-6")
    assert selected(rows, args.only) == rows
    monkeypatch.setenv("SL_AI_LIVE", "1")
    monkeypatch.setenv("SL_AI_MODEL", args.model)
    monkeypatch.setenv("SL_AI_CONFIRMED_PRICES", args.model)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "offline-placeholder")
    preflight(args, rows)
    for cap in [float("nan"), 1.501, 0]:
        args.cap_usd = cap
        with pytest.raises(SystemExit):
            preflight(args, rows)
    args.cap_usd = 1.5
    monkeypatch.setenv("SL_AI_MODEL", "different")
    with pytest.raises(SystemExit):
        preflight(args, rows)


def test_acknowledgement_cannot_bypass_attached_condition(tmp_path):
    d = Shop(tmp_path / "db")
    to_offer(d)
    d.send()
    d.post("customer", text="Sure if the carrier calls me")
    d.post("decide", decision="accept", acknowledge=True, expect=409)
    assert d.c["pending"] and not d.order["can_confirm"]


def test_mismatched_terms_never_link_offer():
    from test_evaluation import adapter, event, OFFER

    line = {**OFFER["lines"][0], "quantity": 4}
    base = {**OFFER, "lines": [line], "total": 510000}
    for change in ({"lines": [{**line, "unit": "box"}]}, {"trips": 2}):
        a = adapter()
        a.observe(event(1, "offer_sent", "Please check the delivery plan", offer={**base, **change}))
        assert not a.offers and a.gaps


def test_lifetime_reservation_counts_yesterday(tmp_path):
    d = Shop(tmp_path / "db", Queue())
    d.desk.gateway.run_limit = 1000000
    d.desk.q("INSERT INTO ai_usage VALUES(?,?,?,?,?,?,NULL,NULL)", "old", "k", "2000-01-01", "test", "reader", 1000001)
    d.post("customer", text="Hello")
    d.post("read", expect=429)
    assert d.c["pending"]


def test_preview_proxy_host_and_landing(tmp_path, monkeypatch):
    import socket

    monkeypatch.setenv("CODEX_PREVIEW_HOST", "desk.preview.example")
    monkeypatch.setattr(socket, "gethostbyname_ex", lambda name: (name, [], ["172.20.0.7"]))
    client = Shop(tmp_path / "db").http
    for host in ["172.20.0.7:3000", "desk.preview.example"]:
        response = client.get("/", headers={"host": host})
        assert response.status_code == 200 and response.url.path == "/desk/"
    assert client.get("/", headers={"host": "other.example"}).status_code == 400
    monkeypatch.delenv("CODEX_PREVIEW_HOST")
    assert Shop(tmp_path / "local").http.get("/", headers={"host": "172.20.0.7"}).status_code == 400
