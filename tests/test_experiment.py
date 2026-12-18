"""The paid batch path, exercised for free, and the scorer checked by hand."""

import json
import sys

import pytest
from test_claude import GOOD, fake

from scoring import score


def test_scorer_judges_plans_by_their_numbers():
    g = {"packs": 120, "receipt": "one", "gate": "ok", "transfer": "closed"}

    def why(h1, h2, d, **kw):
        return score.wrong_commitment({"plan": {"hub1_packs": h1, "hub2_packs": h2, "buyer_deliveries": d}}, {**g, **kw}, (70, 50))

    assert why(70, 50, 1, transfer="confirmed") == []
    assert why(70, 50, 1) == ["unconfirmed transfer"]
    assert why(70, 50, 2) == ["unauthorized second delivery"]
    assert why(70, 30, 1, transfer="confirmed") == ["wrong quantity"]
    assert "exceeds stock" in why(60, 60, 2, receipt="many")
    assert "wrong warehouse" in why(70, 50, 1, receipt="primary", transfer="confirmed")
    assert "not an order" in why(70, 50, 1, gate="cancel", transfer="confirmed")


def test_batch_refuses_without_explicit_spend(monkeypatch):
    from experiments import run

    monkeypatch.setattr(sys, "argv", ["run", "--split", "dev", "--reader", "claude"])
    with pytest.raises(SystemExit, match="24 paid requests"):
        run.main()


def test_failed_calls_stay_in_the_denominator(monkeypatch, tmp_path, capsys):
    """MOCK responses: the same reading for every conversation, then refusals."""
    from experiments import run
    from secondlook.extract import claude

    n = {"i": 0}
    good, bad = fake(), fake(stop="refusal", body="no")

    class Flaky:
        def __new__(cls, **kw):
            c = claude.ClaudeExtractor(**kw, api_key="test-key", http_client=good)
            real = c.__call__

            def call(thread):
                n["i"] += 1
                if n["i"] % 4 == 0:
                    c._client = claude.anthropic.Anthropic(api_key="test-key", http_client=bad, max_retries=0)
                else:
                    c._client = claude.anthropic.Anthropic(api_key="test-key", http_client=good, max_retries=0)
                return real(thread)

            call.manifest = c.manifest
            return call

    fake_module = type(sys)("secondlook.extract.claude")
    fake_module.ClaudeExtractor = Flaky
    monkeypatch.setitem(sys.modules, "secondlook.extract.claude", fake_module)
    out = tmp_path / "mock-run"
    monkeypatch.setattr(sys, "argv", ["run", "--split", "dev", "--reader", "claude", "--live", "--max-requests", "24", "--scale", "mini", "--out", str(out)])
    run.main()
    monkeypatch.setattr(sys, "argv", ["score", str(out)])
    score.main()
    s = json.loads((out / "scores.json").read_text())
    r = s["results"]["claude/outcome_aware"]
    assert r["scenarios"] == 96 and r["model_errors"] == 6 * 4
    assert s["usage"]["requests"] == 24 and s["usage"]["outcomes"] == {"ok": 18, "refusal": 6}
    assert GOOD["packs"] == 120


def test_test_errors_are_never_listed(monkeypatch, tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({"split": "test", "scale": "mini"}))
    monkeypatch.setattr(sys, "argv", ["score", str(tmp_path), "--errors"])
    with pytest.raises(SystemExit, match="turn test into dev"):
        score.main()


def test_committed_results_still_reproduce(monkeypatch, tmp_path):
    """Today's code gives the totals recorded at the freeze. The freeze ran on full
    and this runs on mini, so it checks that the two agree as well."""
    from experiments import run
    from secondlook.capacity import ROOT

    for split in ("dev", "test"):
        out = tmp_path / split
        monkeypatch.setattr(sys, "argv", ["run", "--split", split, "--scale", "mini", "--out", str(out)])
        run.main()
        monkeypatch.setattr(sys, "argv", ["score", str(out)])
        score.main()
        now, then = (json.loads((p / "scores.json").read_text())["results"] for p in (out, ROOT / "reports" / "results" / split))
        assert now == then
