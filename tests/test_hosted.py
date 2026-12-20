from fastapi.testclient import TestClient
from secondlook.hosted import Demo


def test_isolation_and_no_live_reader(monkeypatch):
    monkeypatch.setenv("SECOND_LOOK_LIVE", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    app = Demo("demo.example")
    url = "https://demo.example"
    a, b = (TestClient(app, base_url=url) for _ in range(2))
    assert a.get("/").is_success and b.get("/").is_success
    assert not a.get("/api/session").json()["claude"]["on"]
    assert a.post("/api/reset").status_code == 403
    assert a.post("/api/cases", headers={"Origin": url}, json={"example":"T02"}).is_success
    assert a.get("/api/cases/T02").json()["decision"]["action"] == "consolidate"
    assert b.get("/api/cases/T02").status_code == 404


def test_demo_serves_only_public_assets_and_trims_requests(monkeypatch):
    from secondlook.hosted import factory, MAX_BYTES
    monkeypatch.delenv("DEMO_HOST", raising=False)
    monkeypatch.setenv("RENDER_EXTERNAL_HOSTNAME", "demo.example")
    app = factory()
    url = "https://demo.example"
    client = TestClient(app, base_url=url)
    assert client.get("/health").status_code == 200
    script = client.get("/web/app.js")
    assert script.status_code == 200 and script.headers["content-encoding"] == "gzip"
    assert not app.sessions
    assert client.get("/api/results").status_code == 401
    assert client.get("https://wrong.example/").status_code == 400
    home = client.get("/")
    cookie = home.headers["set-cookie"].lower()
    assert all(x in cookie for x in ("secure", "httponly", "samesite=strict", "path=/"))
    assert "connect-src 'self'" in home.headers["content-security-policy"]
    headers = {"Origin": url}
    assert client.post("/api/start", headers={"Origin": "https://other.example"}).status_code == 403
    assert client.post("/api/start", headers=headers, content=b"a" * (MAX_BYTES + 1)).status_code == 413
    data = client.post("/api/start", headers=headers)
    assert data.status_code == 200 and "no-store" in data.headers["cache-control"]
    assert len(data.json()["session"]["examples"]) == 26
    for path in ("/api/docs", "/api/openapi.json", "/cases/test.jsonl", "/eval/gold.jsonl", "/.env", "/web/.env"):
        assert client.get(path).status_code == 404
    assert client.get("/api/cases/T02?reader=claude").json()["code"] == "EXTRACTOR_OFF"


def test_held_stock_is_private_and_expiry_discards_session():
    demo = Demo("demo.example")
    url = "https://demo.example"
    a, b = [TestClient(demo, base_url=url, headers={"Origin": url}) for _ in range(2)]
    for client in (a, b):
        client.get("/")
        client.post("/api/start").raise_for_status()
    v = a.get("/api/cases/T02").json()
    approval = a.post("/api/cases/T02/approve", json={
        "approver": "Demo", "reader": "rules", "policy": "outcome_aware", "token": v["token"]
    }).json()
    a.post("/api/apply", json={**approval, "idempotency_key": "hold-a"}).raise_for_status()
    assert a.get("/api/cases/T02").json()["hold"]
    assert not b.get("/api/cases/T02").json()["hold"]
    for client in (a, b):
        client.post("/api/cases", json={"example": "T01"}).raise_for_status()
    assert a.get("/api/cases/T01").json()["other_holds"] != b.get("/api/cases/T01").json()["other_holds"]
    old = a.cookies["__Host-desk"]
    demo.sessions[old]["start"] -= 1801
    assert a.get("/api/session").status_code == 401
    assert old not in demo.sessions and b.get("/api/session").is_success
    a.get("/")
    assert a.cookies["__Host-desk"] != old
    assert not a.post("/api/start").json()["view"]["hold"]
