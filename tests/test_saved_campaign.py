"""Audit the published reports without sending a message or opening answer keys."""
import json
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

from scoring.score import check_inputs

REPORTS = Path(__file__).resolve().parents[1] / "reports"


def load(path):
    return json.loads(path.read_text(), parse_float=Decimal)


def test_frozen_results_reconcile_with_the_run_summary():
    summary = load(REPORTS / "claude-v1/summary.json")
    assert summary["complete"] and summary["run_id"] == "50463075978"
    assert summary["reservations"] == 150 and summary["unresolved_micro_usd"] == 0
    models = ("claude-haiku-5-5", "claude-sonnet-5-5", "claude-opus-5-5")
    expected = [(model, split, n) for model in models for split, n in (("dev", 24), ("test", 26))]
    assert [(r["model"], r["split"], r["planned"]) for r in summary["batches"]] == expected

    total = reserved = 0
    prompts = set()
    for batch in summary["batches"]:
        split, model, n = batch["split"], batch["model"], batch["planned"]
        assert batch["complete"] and batch["served"] == batch["attempted"] == n
        assert sum(batch["outcomes"].values()) == n
        dirs = (REPORTS / "results").glob(f"{split}-claude-*")
        folder, = [d for d in dirs if load(d / "manifest.json")["claude"]["model"] == model]
        manifest = load(folder / "manifest.json")
        check_inputs(manifest)
        assert manifest["split"] == split and manifest["conversations"] == n
        meta = json.loads((folder / "manifest.json").read_text())["claude"]
        digest = sha256(json.dumps(meta, sort_keys=True).encode()).hexdigest()[:16]
        assert folder.name.endswith(digest)
        prompts.add(meta["prompt_and_schema"])
        assert (meta["max_tokens"], meta["effort"], meta["retries"]) == (2200, "medium", 0)

        data = load(folder / "scores.json")
        usage = data["usage"]
        assert usage["requests"] == n and data["split"] == split
        for key in ("input_tokens", "output_tokens", "outcomes"):
            assert usage[key] == batch[key]
        inp, out = manifest["claude"]["usd_per_million"]
        micro = inp * usage["input_tokens"] + out * usage["output_tokens"]
        assert usage["usd"] == batch["known_usd"] == micro / Decimal(1_000_000)
        total += micro
        reserved += n * (inp * 13_500 + out * 2_200)
        assert "per_conversation" not in (folder / "scores.json").read_text()
        for policy in ("ask_if_missing", "ask_if_short", "outcome_aware"):
            metrics = data["results"]["claude/" + policy]
            assert metrics["scenarios"] == n * 4 and metrics["conversations"] == n
            assert metrics["model_errors"] == 4 * (n - usage["outcomes"].get("ok", 0))
            assert 4 * metrics["conversations_all_correct"] <= metrics["correct_action"] <= n * 4
            assert 0 <= metrics["wrong_commitments"] <= metrics["plans_proposed"]

    assert len(prompts) == 1
    assert total == Decimal("1129169.2")
    assert 0 <= summary["usage_rounded_up_micro_usd"] - total < summary["reservations"]
    assert reserved == summary["reserved_micro_usd"] == 7_472_500 < summary["limit_micro_usd"] == 8_000_000
