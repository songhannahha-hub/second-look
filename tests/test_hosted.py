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
