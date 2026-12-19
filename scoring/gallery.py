"""Export the SQL action mismatches and plan checks from a development run."""
import json
from pathlib import Path

from .score import ROOT, _jsonl, _key, _stock, check_inputs, validate_run, wrong_commitment


def gallery(run: Path) -> list[dict]:
    manifest = json.loads((run / "manifest.json").read_text())
    if manifest["split"] != "dev" or "sql" not in manifest["readers"]:
        raise ValueError("The failure gallery requires a development SQL run.")
    check_inputs(manifest)
    key = _key("dev")
    stock = _stock("dev", manifest["scale"])
    predictions = _jsonl(run / "predictions.jsonl")
    readings = _jsonl(run / "readings.jsonl")
    validate_run(manifest, key, readings, predictions)
    cases = {x["case_id"]: x for x in _jsonl(ROOT / "cases/dev.jsonl")}
    sql = {x["thread"]: x for x in readings if x["reader"] == "sql"}
    errors = []
    for row in predictions:
        if (row["reader"], row["policy"]) != ("sql", "outcome_aware"):
            continue
        cid = row["case_id"]
        expected, case = key[cid], cases[cid]
        if row["action"] == expected["decision"]:
            continue
        reading = sql[case["thread"]]
        fields = [name for name in ("packs", "receipt", "gate") if reading[name] != expected[name]]
        errors.append({
            "thread": case["thread"], "transfer": case["transfer"], "hold": case["additional_hold_each_color_hub2"],
            "expected": expected["decision"], "observed": row["action"], "fields": fields,
            "plan_issues": wrong_commitment(row, expected, stock[cid]),
            "differences": {name: {"sql": reading[name], "reference": expected[name]} for name in fields},
            "turns": case["turns"],
        })
    return errors


if __name__ == "__main__":
    errors = gallery(ROOT / "runs/repro-dev")
    (ROOT / "secondlook/web/errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=2) + "\n")
