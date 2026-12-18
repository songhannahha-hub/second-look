"""Export only development errors from the offline reproduction."""
import json
from .score import ROOT, _jsonl, _key


def export():
    run = ROOT / "runs/repro-dev"
    if json.loads((run / "manifest.json").read_text())["split"] != "dev":
        raise ValueError("Development runs only")
    key = _key("dev")
    cases = {x["case_id"]: x for x in _jsonl(ROOT / "cases/dev.jsonl")}
    readings = {x["thread"]: x for x in _jsonl(run / "readings.jsonl") if x["reader"] == "sql"}
    errors = []
    for row in _jsonl(run / "predictions.jsonl"):
        if (row["reader"], row["policy"]) != ("sql", "outcome_aware"):
            continue
        cid = row["case_id"]
        expected, case = key[cid], cases[cid]
        if row["action"] == expected["decision"]:
            continue
        reading = readings[case["thread"]]
        fields = [name for name in ("packs", "receipt", "gate") if reading[name] != expected[name]]
        errors.append(dict(thread=case["thread"], transfer=case["transfer"], hold=case["additional_hold_each_color_hub2"],
                           expected=expected["decision"], observed=row["action"], fields=fields, turns=case["turns"]))
    (ROOT / "secondlook/web/errors.json").write_text(json.dumps(errors, ensure_ascii=False, indent=2)+"\n")


if __name__ == "__main__":
    export()
