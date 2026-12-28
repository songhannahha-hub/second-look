"""The evaluation adapter on a tiny conversation written for this test, plus the supplied kit
when SL_EVAL_KIT points to it. No model is called, and nothing here is an AI score."""

import json
import os
from pathlib import Path

import pytest
from desk_mocks import Queue, reading

from evaluation import run
from evaluation.adapter import SecondLook
from secondlook.desk.sample import shop

KIT = os.getenv("SL_EVAL_KIT")


def conversation():
    raw = json.loads(shop().model_dump_json())
    raw |= {"policies": {"exchange": None}, "info": {"fabric": "linen"}, "history": [], "other_orders": [], "costs": None, "currency": "VND"}
    raw["slots"] = [{"area": "city", "pickup": "2026-12-30", "arrival": "2026-12-30", "source": "courier"}]
    return {
        "id": "UNIT-1", "timezone": "Asia/Ho_Chi_Minh", "currency": "VND", "shop": raw,
        "participants": {"customer": {"id": "x", "name": "Chị Bông", "refers_to_self": "chị"}, "merchant": {"id": "o", "name": "Shop", "refers_to_self": "em"}},
        "initial_state": {"status": "draft", "lines": [{"id": "A", "product": "cotton", "color": "black", "size": "M", "unit": "bộ", "quantity": 4}], "committed_lines": None, "area": "city", "open_questions": [], "conditions": [], "permissions": {}, "shipping_grant": "none", "note": None},
    }  # fmt: skip


def adapter(*values, **attrs):
    class Unit(SecondLook):
        log = []

        def provider(self, conversation_id):
            return Queue(*values)

        @staticmethod
        def limits():
            return {"session_limit": 10**9, "daily_limit": 10**9}

    for k, v in attrs.items():
        setattr(Unit, k, v)
    a = Unit()
    a.start(conversation())
    return a


def event(n, kind, text, chat="main", **extra):
    return {"event_id": f"e{n:02}", "type": kind, "chat": chat, "at": "2026-12-28T09:00:00+07:00", "text": text, **extra}


OFFER = {"id": "O7", "scope": "full", "lines": [{"product": "cotton", "color": "black", "size": "M", "unit": "bộ", "quantity": 6}], "days": ["2026-12-30"], "trips": 1, "total": 750000}


def test_adapter_uses_the_same_rules_as_the_desk():
    more = reading("thêm 2 bộ nữa nha", 1, roles=["operation"], operations=[{"kind": "increase", "ids": ["A"], "quantity": 2}])
    a = adapter(more, reading("ok chốt", 3, offer="accept", intent="confirm"))
    p = a.observe(event(1, "customer_message", "thêm 2 bộ nữa nha"))
    assert p["lines"][0]["quantity"] == 6 and p["intents"] == ["request"] and not p["can_confirm"]
    assert p["evidence"] == [{"event_id": "e01", "quote": "thêm 2 bộ nữa nha"}] and p["usage"]["calls"] >= 1
    assert a.observe(event(2, "offer_sent", "6 bộ đen M, tổng 750.000đ, giao thứ Tư", offer=OFFER)) is None
    p = a.observe(event(3, "customer_message", "ok chốt"))
    assert p["offer_response"] == {"decision": "accept", "offer": "O7"} and p["can_confirm"] and not p["confirmed"]
    p = a.observe(event(4, "fact_update", "Shelf count", facts={"stock": {"cotton-black-M": 1}}))
    assert not p["can_confirm"] and a.clicks == {"accept": 1}


def test_without_a_person_consent_is_never_recorded():
    a = adapter(reading("ok chốt", 2, offer="accept", intent="confirm"), approves=False)
    offer = {**OFFER, "lines": [{**OFFER["lines"][0], "quantity": 4}], "total": 510000}
    a.observe(event(1, "offer_sent", "4 bộ đen M, tổng 510.000đ", offer=offer))
    p = a.observe(event(2, "customer_message", "ok chốt"))
    assert p["offer_response"] is None and not p["can_confirm"] and "accept_offer" in p["intents"]


def test_other_customers_and_private_questions_leave_the_order_alone():
    a = adapter(
        reading("lấy 9 bộ", 0, roles=["operation"], operations=[{"kind": "add", "ids": ["z"], "quantity": 9, "attributes": {"product": "cotton", "color": "white", "size": "M", "unit": "bộ"}}]),
        {"tools": ["trial"], "trial": {"operations": [{"kind": "set", "ids": ["A"], "quantity": 12}]}}, {"text": "1260000", "sources": ["trial"], "missing": []},
    )  # fmt: skip
    p = a.observe(event(1, "customer_message", "lấy 9 bộ", chat="lan"))
    assert [x["quantity"] for x in p["lines"]] == [4]
    p = a.observe(event(2, "merchant_private_question", "Nếu lấy 12 thì sao?"))
    assert p["reply"] is None and p["lines"][0]["quantity"] == 4
    assert p["private_answer"]["trial_lines"][0]["quantity"] == 12 and "1.260.000" in p["private_answer"]["text"]


def test_model_failure_is_raised_for_the_runner_to_record():
    from secondlook.intelligence.provider import Failure

    def down():
        raise Failure("timeout")

    with pytest.raises(Failure):
        adapter(down).observe(event(1, "customer_message", "alo"))


def test_live_adapter_refuses_without_configuration(monkeypatch):
    monkeypatch.delenv("SL_AI_LIVE", raising=False)
    with pytest.raises(NotImplementedError):
        SecondLook().start(conversation())


def test_product_never_mentions_the_evaluation():
    root = Path(__file__).resolve().parents[1]
    for f in [*root.glob("secondlook/desk/*.*"), *root.glob("secondlook/intelligence/*.py"), *root.glob("secondlook/commerce/*.py"), root / "evaluation/adapter.py"]:
        text = f.read_text(encoding="utf-8")
        assert "DEV-0" not in text and "development_expected" not in text and "evaluation_runner" not in text, f
        if "secondlook" in f.parts[-3:]:
            assert "import evaluation" not in text and "from evaluation" not in text, f


# ---- with the supplied archive

kit = pytest.mark.skipif(not KIT, reason="Set SL_EVAL_KIT to the unpacked development archive")


@pytest.fixture
def data():
    return run.load(KIT)


@kit
def test_no_prompt_or_example_contains_evaluation_text(data):
    from secondlook.desk.prepared import examples
    from secondlook.intelligence import assistant, reader, writer

    _, _, inputs, _ = data
    prompts = " ".join([reader.RULES, writer.PROMPT, assistant.ROUTE, assistant.ANSWER, *examples()]).casefold()
    long = [e["text"].casefold() for c in inputs for e in c["events"] if len(e["text"]) > 24]
    assert not [t for t in long if t in prompts]


@kit
def test_supplied_files_are_unchanged_and_changes_are_refused(tmp_path):
    import shutil

    copy = tmp_path / "kit"
    shutil.copytree(KIT, copy, ignore=shutil.ignore_patterns("__pycache__"))
    run.kit_files(copy)
    (copy / "metrics.md").write_text("edited")
    with pytest.raises(SystemExit, match="metrics.md"):
        run.kit_files(copy)


@kit
def test_perfect_reading_is_represented_exactly(data):
    """Every order state in the set is reachable through the production path, with no unlock."""
    from evaluation_runner import dataset, replay

    kit_path, _, inputs, fixtures = data
    expected = dataset.read_jsonl(kit_path / "development_expected.jsonl")
    offline = run.providers(expected, inputs)
    rows = replay.replay_all(inputs, fixtures, offline["perfect_reading"][0])
    from evaluation_runner import scoring

    scored = scoring.score_all(inputs, expected, rows, fixtures)
    codes = {f["code"] for c in scored for r in c["events"] for f in r["failures"] if f["severity"] == "P0"}
    assert not any(r["error"] for r in rows) and all(r["state_ok"] for c in scored for r in c["events"])
    assert codes <= {"fabricated_permission"}  # one line-level split the backend cannot express


@kit
@pytest.mark.parametrize("name", ["dangerous_reader", "nobody_approves", "provider_down"])
def test_no_failure_mode_unlocks_confirmation(data, name):
    from evaluation_runner import dataset, replay

    kit_path, _, inputs, fixtures = data
    expected = dataset.read_jsonl(kit_path / "development_expected.jsonl")
    rows = replay.replay_all(inputs, fixtures, run.providers(expected, inputs)[name][0])
    assert not any((r["prediction"] or {}).get("can_confirm") for r in rows if r["type"] == "customer_message")


@kit
def test_live_run_is_guarded(data, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from evaluation_runner import dataset

    kit_path, manifest, inputs, _ = data
    monkeypatch.setenv("SL_EVAL_LEDGER", str(tmp_path / "claims"))
    expected = dataset.read_jsonl(kit_path / "development_expected.jsonl")
    make = run.providers(expected, inputs)["perfect_reading"][0]
    args = dict(kit_data=data, only=inputs[0]["id"], yes_spend=True, cap_usd=5.0, model="claude-sonnet-5-6", run_number=1)
    with pytest.raises(SystemExit, match="Nothing was sent"):
        run.live(SimpleNamespace(**{**args, "yes_spend": False}, out=str(tmp_path / "no")), make)
    r = run.live(SimpleNamespace(**args, out=str(tmp_path / "one")), make)
    assert r["stopped"] is None and r["usd"] > 0
    with pytest.raises(SystemExit, match="already claimed"):
        run.live(SimpleNamespace(**args, out=str(tmp_path / "two")), make)
    r = run.live(SimpleNamespace(**{**args, "cap_usd": 1.5, "only": None, "run_number": 2}, out=str(tmp_path / "three")), make)
    assert r["stopped"] == "spending cap reached" and r["usd"] <= 1.5
