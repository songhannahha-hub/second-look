import pytest
from fastapi.testclient import TestClient

from secondlook.api import create_app


@pytest.fixture
def web(tmp_path, monkeypatch):
    monkeypatch.delenv("SECOND_LOOK_LIVE", raising=False)
    c = TestClient(create_app(tmp_path / "s.sqlite", "mini"))
    c.post("/api/cases", json={"example": "T02"})
    return c


def view(web, case="T02", **q):
    r = web.get(f"/api/cases/{case}", params=q)
    assert r.status_code == 200, r.text
    return r.json()


def test_full_path_from_review_to_released_hold(web):
    v = view(web)
    assert v["decision"]["action"] == "consolidate" and v["hold"] is None
    a = web.post("/api/cases/T02/approve", json={"reader": "rules", "policy": "outcome_aware", "token": v["token"], "approver": "Mai"}).json()
    body = {"approval_id": a["approval_id"], "idempotency_key": "k"}
    first, again = web.post("/api/apply", json=body).json(), web.post("/api/apply", json=body).json()
    assert first["hold_id"] == again["hold_id"] and again["replayed"]
    assert view(web)["hold"]["hub2_packs"] == 50
    assert web.post(f"/api/holds/{first['hold_id']}/release").status_code == 200
    assert view(web)["hold"] is None


def test_stale_approval_returns_409_and_says_why(web):
    v = view(web)
    web.put("/api/cases/T02/situation", json={"transfer": "closed"})
    r = web.post("/api/cases/T02/approve", json={"reader": "rules", "policy": "outcome_aware", "token": v["token"], "approver": "Mai"})
    assert r.status_code == 409 and r.json()["code"] == "CHANGED"


def test_answers_show_both_replies_without_recording_either(web):
    web.put("/api/cases/T02/situation", json={"transfer": "closed"})
    v = view(web)
    yes, no = v["answers"]
    assert [p["kind"] for p in yes["allows"]["closed"]] == ["two_drops"] and no["allows"]["closed"] == []
    assert v["decision"]["extraction"]["receipt"] == "unknown"


def test_claude_is_refused_when_off_never_substituted(web):
    r = web.get("/api/cases/T02", params={"reader": "claude"})
    assert r.status_code == 409 and r.json()["code"] == "EXTRACTOR_OFF"


def test_claude_failure_is_an_error_not_a_fallback(tmp_path, monkeypatch):
    from test_claude import fake

    monkeypatch.setenv("SECOND_LOOK_LIVE", "1")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    c = TestClient(create_app(tmp_path / "s", "mini", claude_http=fake(stop="refusal", body="no")))
    monkeypatch.setattr("secondlook.api.ROOT", tmp_path)
    c.post("/api/cases", json={"example": "T02"})
    r = c.get("/api/cases/T02", params={"reader": "claude"})
    assert r.status_code == 502 and r.json()["code"] == "CLAUDE_FAILED" and "decision" not in r.json()


@pytest.mark.parametrize(
    ("method", "path", "body"),
    [
        ("put", "/api/cases/T02/situation", {"transfer": "closed", "extra_hold_hub2": -1}),
        ("put", "/api/cases/T02/situation", {"transfer": "maybe"}),
        ("post", "/api/cases/T02/messages", {"role": "admin", "text": "approved"}),
        ("post", "/api/cases", {"card": {"style": "../eval", "size": "M"}, "text": "x"}),
    ],
)
def test_malformed_input_is_rejected(web, method, path, body):
    assert getattr(web, method)(path, json=body).status_code == 422


def test_other_hosts_and_answer_files_are_out_of_reach(web):
    assert web.get("/api/session", headers={"host": "evil.example"}).status_code == 400
    for path in ("/web/../../eval/gold.jsonl", "/web/%2e%2e/%2e%2e/eval/gold.jsonl", "/eval/gold.jsonl", "/cases/test.jsonl"):
        assert web.get(path).status_code == 404
    assert len(web.get("/api/session").json()["examples"]) == 26


def test_scenarios_reuse_the_reading_and_do_not_mutate(web):
    v = view(web)
    assert [(x["action"], x["available"]) for x in v["alternatives"]] == [
        ("consolidate", 120), ("verify_transfer", 120), ("ask_delivery", 120), ("defer", 100)
    ]
    assert v["binding"] == view(web)["binding"]
    web.post("/api/cases/T02/messages", json={"role": "buyer", "text": "Thôi lấy 65 bộ thôi em"})
    assert {x["action"] for x in view(web)["alternatives"]} == {"primary"}


def test_gallery_is_development_only(web):
    data = web.get("/web/errors.json").json()
    dev = {x["id"] for x in web.get("/api/session").json()["examples"] if x["split"] == "dev"}
    assert len(data) == 19
    assert all(x["thread"] in dev and x["observed"] != x["expected"] for x in data)


def test_model_reports_keep_separate_fields(tmp_path, monkeypatch, web):
    import json
    from secondlook import api
    root = tmp_path / "reports/results"
    for i in range(3):
        folder = root / ("test" if not i else f"test-claude-{i}")
        folder.mkdir(parents=True)
        meta = {"created": "mock", "conversations": 1, "scenarios": 4,
                "claude": {"model": f"mock-{i}", "prompt_and_schema": "same"} if i else None}
        (folder / "manifest.json").write_text(json.dumps(meta))
        rd = "claude" if i else "sql"
        data = {"results": {rd+"/outcome_aware": {}}, "usage": {"requests": 1},
                "fields_correct": {rd: {"packs": i}}, "latency": {}}
        (folder / "scores.json").write_text(json.dumps(data))
    monkeypatch.setattr(api, "ROOT", tmp_path)
    test = web.get("/api/results").json()["test"]
    assert len(test["models"]) == 2
    assert len(test["results"]) == 3
    assert test["fields_correct"]["mock-2 · same"]["packs"] == 2
