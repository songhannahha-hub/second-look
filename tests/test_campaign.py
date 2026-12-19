"""Exercise the entire one-shot workflow against an in-process provider only."""
import json
import sqlite3

import httpx2
import pytest
from test_claude import GOOD

from experiments import campaign
from scoring import score
from secondlook import spend
from secondlook.extract import claude


@pytest.fixture
def simulation(tmp_path, monkeypatch):
    state = dict(calls=[], count=1900, served=None)
    for name in ("cases", "eval", "mini", "capacity.sql"):
        (tmp_path / name).symlink_to(score.ROOT / name)
    monkeypatch.setattr(score, "ROOT", tmp_path)
    monkeypatch.setattr(campaign, "RUNS", tmp_path / "runs")
    monkeypatch.setattr(campaign, "LEDGER", tmp_path / "ledger.sqlite")
    monkeypatch.setattr(campaign, "REPORT", tmp_path / "reports/claude-v1")
    monkeypatch.setattr(campaign.time, "sleep", lambda _: None)
    for key, value in dict(ANTHROPIC_API_KEY="dummy-value", GITHUB_ACTIONS="true", GITHUB_RUN_ATTEMPT="1",
                           GITHUB_SHA="local", GITHUB_RUN_ID="mock", SECOND_LOOK_CONFIRMED_PRICES="").items():
        monkeypatch.setenv(key, value)

    def handler(req):
        if req.method == "GET":
            return httpx2.Response(200, json={
                "id": req.url.path.split("/")[-1], "lifecycle": "active", "max_tokens": 128000,
                "max_input_tokens": 1000000, "capabilities": {"effort": {"medium": {"supported": True}},
                                                            "structured_outputs": {"supported": True}}})
        body = json.loads(req.content)
        if req.url.path.endswith("/count_tokens"):
            return httpx2.Response(200, json={"input_tokens": state["count"]})
        assert req.url.path == "/v1/messages"
        assert body["max_tokens"] == 2200 and body["output_config"]["effort"] == "medium"
        assert body["service_tier"] == "standard_only" and body["inference_geo"] == "global"
        assert "tools" not in body and "cache_control" not in body
        state["calls"].append(body["model"])
        n = len(state["calls"])
        return httpx2.Response(200, json={
            "id": f"private-id-{n}", "type": "message", "role": "assistant",
            "model": state["served"] or body["model"], "stop_reason": "end_turn",
            "content": [{"type": "text", "text": json.dumps(GOOD)}],
            "usage": {"input_tokens": 1900, "output_tokens": 300}})

    def reader(**kwargs):
        return claude.ClaudeExtractor(**kwargs, ledger=campaign.LEDGER,
                                      http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))

    monkeypatch.setattr(campaign, "ClaudeExtractor", reader)
    return state


def test_all_models_once_and_only_aggregates(simulation, tmp_path):
    assert campaign.CEILING == 7_472_500 < spend.LIMIT == 8_000_000
    campaign.generate()
    campaign.publish()
    assert simulation["calls"] == [model for model in campaign.MODELS for _ in range(50)]
    summary = json.loads((campaign.REPORT / "summary.json").read_text())
    assert summary["complete"] and summary["reserved_micro_usd"] == campaign.CEILING
    assert summary["unresolved_micro_usd"] == 0
    assert summary["usage_rounded_up_micro_usd"] == 1_037_000
    files = list((tmp_path / "reports").rglob("*.json"))
    assert len(files) == 13
    for path in files:
        assert all(x not in path.read_text() for x in ("private-id-", "dummy-value", "per_conversation", GOOD["note"]))
    with pytest.raises(SystemExit, match="fresh runner"):
        campaign.generate()
    assert len(simulation["calls"]) == 150


def test_budget_stop_preserves_completed_and_partial_results(simulation, monkeypatch, tmp_path):
    # Only 25 full reservations fit, even though each call actually costs less.
    monkeypatch.setattr(spend, "LIMIT", 25 * claude.allowance(campaign.MODELS[0]))
    with pytest.raises(SystemExit, match="halted"):
        campaign.generate()
    with pytest.raises(SystemExit, match="Incomplete"):
        campaign.publish()
    assert len(simulation["calls"]) == 25
    assert len(list((tmp_path / "reports/results").glob("dev-*/scores.json"))) == 1
    partial = json.loads((campaign.REPORT / "partial-scores.json").read_text())
    assert partial["usage"]["requests"] == 1 and partial["usage"]["usd"] is None
    assert partial["results"]["claude/outcome_aware"]["model_errors"] == 25 * 4


def test_rejected_metadata_or_input_cannot_trigger_another_generation(simulation, monkeypatch):
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "2")
    with pytest.raises(SystemExit, match="first"):
        campaign.generate()
    monkeypatch.setenv("GITHUB_RUN_ATTEMPT", "1")
    simulation["count"] = 5400
    with pytest.raises(SystemExit, match="halted"):
        campaign.generate()
    assert not simulation["calls"] and not campaign.LEDGER.exists()


def test_wrong_model_halts_with_unsettled_reservation(simulation):
    simulation["served"] = "unexpected"
    with pytest.raises(SystemExit, match="halted"):
        campaign.generate()
    assert len(simulation["calls"]) == 1
    with sqlite3.connect(campaign.LEDGER) as db:
        assert db.execute("SELECT estimate,actual FROM spend").fetchall() == [(2450, None)]
