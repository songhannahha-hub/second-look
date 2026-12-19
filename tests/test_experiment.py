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
        now, then = (json.loads((p / "scores.json").read_text()) for p in (out, ROOT / "reports" / "results" / split))
        assert now["results"] == then["results"]
        assert now["fields_correct"] == then["fields_correct"]
        if split == "dev":
            from scoring.gallery import gallery

            assert gallery(out) == json.loads((ROOT / "secondlook/web/errors.json").read_text())


def test_duplicate_prediction_cannot_inflate_accuracy():
    key = {"x": {"thread": "one", "decision": "defer", "packs": 101}}
    row = {"case_id": "x", "action": "defer", "packs": 101, "plan": None}
    with pytest.raises(ValueError, match="exactly one"):
        score.score([row, row], key, {"x": (70, 30)})


def test_failed_reader_cannot_earn_credit_for_a_null_quantity():
    key = {"x": {"thread": "one", "decision": "ask_unit", "packs": None}}
    failure = {"case_id": "x", "action": "model_error", "packs": None, "plan": None}
    result = score.score([failure], key, {"x": (70, 30)})
    assert result["model_errors"] == 1
    assert result["correct_quantity"] == result["correct_action"] == 0
    assert result["missed_questions"] == 1


def test_scorer_rejects_incomplete_or_mixed_runs():
    policies = ["ask_if_missing", "ask_if_short", "outcome_aware"]
    man = {"scenarios": 4, "conversations": 1, "readers": ["rules"], "policies": policies}
    key = {str(i): {"thread": "one"} for i in range(4)}
    readings = [{"reader": "rules", "thread": "one", "packs": 150}]
    rows = [
        {**readings[0], "policy": policy, "case_id": cid, "action": "defer", "plan": None}
        for policy in policies for cid in key
    ]
    score.validate_run(man, key, readings, rows)
    for corrupted in [rows[4:], rows[1:] + [rows[-1]], rows[:-1] + [dict(rows[-1], packs=20)],
                      rows[:-1] + [dict(rows[-1], thread="another")], rows[:-1] + [dict(rows[-1], action="primary")]]:
        with pytest.raises(ValueError):
            score.validate_run(man, key, readings, corrupted)
    with pytest.raises(ValueError, match="one reading"):
        score.validate_run(man, key, readings * 2, rows)


def test_changed_input_cannot_be_scored_with_old_predictions():
    man = {"split": "dev", "scale": "mini", "inputs": {"cases/dev.jsonl": "incorrect"}}
    with pytest.raises(ValueError, match="manifest"):
        score.check_inputs(man)
