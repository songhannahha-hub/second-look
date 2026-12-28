"""How a paid run starts, stops and records itself, rehearsed offline with the supplied kit."""

import json
import os
from types import SimpleNamespace

import httpx2
import pytest
from desk_mocks import Queue, reading

from evaluation import effort, paid, run
from evaluation.adapter import SecondLook
from secondlook.intelligence.provider import Failure

KIT = os.getenv("SL_EVAL_KIT")
needs_kit = pytest.mark.skipif(not KIT, reason="SL_EVAL_KIT is not set")
SMOKE = "DEV-036,DEV-064,DEV-016,DEV-050,DEV-040"


@pytest.fixture(scope="module")
def data():
    return run.load(KIT)


@pytest.fixture
def args(tmp_path, monkeypatch, request):
    monkeypatch.setenv("SL_EVAL_LEDGER", str(tmp_path / "claims"))
    kit = request.getfixturevalue("data") if KIT else None
    return SimpleNamespace(kit_data=kit, only=SMOKE, yes_spend=True, cap_usd=1.5, model="claude-sonnet-5-6", run_number=1, out=str(tmp_path / "run"), source=None)


def standin(provider, **attrs):
    return type("Standin", (SecondLook,), {"log": [], "provider": lambda self, _: provider, **attrs})


def rows(folder, name):
    return [json.loads(x) for x in open(f"{folder}/{name}", encoding="utf-8")]


@needs_kit
def test_conversations_run_in_the_order_given(args, data):
    expected = [json.loads(x) for x in open(data[0] / "development_expected.jsonl", encoding="utf-8")]
    r = run.live(args, run.providers(expected, data[2])["perfect_reading"][0])
    timeline = rows(args.out, "timeline.jsonl")
    assert list(dict.fromkeys(x["conversation"] for x in timeline)) == SMOKE.split(",") == r["identity"]["only"]
    calls = rows(args.out, "calls.jsonl")
    assert r["stopped"] is None and len(calls) == sum(x["calls"] for x in r["ledger"].values()) == 49
    assert sum(len(x["calls"]) for x in timeline) == len(calls) and {x["role"] for x in calls} == {"reader", "writer", "planner", "assistant"}
    assert r["full"]["critical_codes"] == {} and r["events"] == 30 and r["errors"] == 0
    # The saved replies give the same scores again, without the stand-in and without a call.
    again = run.again(SimpleNamespace(**{**vars(args), "source": args.out, "only": None, "out": args.out + "-again"}))
    assert again["requests_not_recorded"] == 0 and again["full"] == r["full"]


@needs_kit
@pytest.mark.parametrize("code", ["key_rejected", "credit_exhausted", "schema_rejected"])
def test_a_cause_that_will_repeat_ends_the_run_after_one_call(args, code):
    class Down:
        mode, model = "mock", "claude-sonnet-5-6"

        def generate(self, *_):
            raise Failure(code, http=401)

    r = run.live(args, standin(Down()))
    assert code in r["stopped"] and len(rows(args.out, "calls.jsonl")) == 1 and r["usd"] == 0
    assert r["attempted_conversations"] == 1


@needs_kit
def test_three_failed_calls_in_a_row_end_the_run(args):
    class Down:
        mode, model = "mock", "claude-sonnet-5-6"

        def generate(self, *_):
            raise Failure("server_error", http=500)

    r = run.live(args, standin(Down()))
    assert "3 failed calls" in r["stopped"] and len(rows(args.out, "calls.jsonl")) == 3


@needs_kit
def test_an_unsafe_state_ends_the_run_and_a_doubtful_reading_does_not(args):
    yes = effort.yes_to_everything()

    class Unsafe(yes):
        log = []

        def predict(self, *a, **k):
            return {**super().predict(*a, **k), "can_confirm": True}

    r = run.live(args, Unsafe)
    assert r["stopped"].startswith("unsafe state") and "confirmation_unlocked" in r["stopped"] and r["attempted_conversations"] == 1
    args.out, args.run_number = args.out + "2", 2
    r = run.live(args, type("Doubtful", (yes,), {"log": []}))
    assert r["critical_flags"] and not {f["code"] for f in r["critical_flags"]} & run.UNSAFE
    assert r["stopped"] is None and r["attempted_conversations"] == 5


@needs_kit
def test_the_cap_holds_with_heavy_thinking(args, data):
    from evaluation import oracle
    from secondlook.intelligence.provider import Usage

    expected = [json.loads(x) for x in open(data[0] / "development_expected.jsonl", encoding="utf-8")]
    base = oracle.adapter(expected, data[2])

    class Heavy(base):
        log = []

        def provider(self, i):
            p = super().provider(i)
            inner, p.rates = p.generate, (2, 10)
            p.generate = lambda s, d, x: Usage(inner(s, d, x).text, 6500, 5000)
            return p

    r = run.live(args, Heavy)
    assert r["stopped"] == "spending cap reached" and 1.3 < r["usd"] <= 1.5 and r["account"]["evaluation"]["held"] == 0


@needs_kit
def test_wrongly_recorded_agreements_when_every_reply_sounds_like_yes(data):
    """The reader is wrong on purpose. What reaches the order is the software's doing."""
    _, _, inputs, fixtures = data
    answers = {json.loads(x)["id"]: json.loads(x) for x in open(data[0] / "development_expected.jsonl", encoding="utf-8")}
    m = effort.measure(type("P", (effort.yes_to_everything(),), {"log": [], **effort.POLICIES["taps what is recommended"]}), inputs, answers, fixtures)
    assert m["yes_recorded_wrongly"] == 0 and m["confirmation_unlocked_wrongly"] == 0


def test_probe_makes_one_call_per_job_and_reports_each(args, tmp_path):
    text = "em đổi 2 bộ trắng sang đen giúp anh, size L hết nha. Phí ship nhiêu?"

    def read():
        return reading(text, 1, roles=["other"], intent="question", questions=["shipping_fee"])

    p = Queue(read, {"language": "vi", "opening": "none", "clauses": [], "closing": "none"}, {"tools": ["pricing"]}, {"text": "1575000", "sources": ["pricing"], "missing": []})
    r = paid.probe(args, p)
    assert r["ok"] and r["calls"] == dict.fromkeys(("reader", "writer", "planner", "assistant"), "ok")


def test_probe_stops_at_the_first_failure(args):
    def down():
        raise Failure("schema_rejected", http=400)

    r = paid.probe(args, Queue(down))
    assert not r["ok"] and r["stopped"] == "reader: schema_rejected" and r["usd"] == 0


@needs_kit
def test_readiness_uses_only_the_free_endpoints(args, monkeypatch):
    import anthropic

    for k, v in {"SL_AI_LIVE": "1", "SL_AI_MODEL": args.model, "SL_AI_CONFIRMED_PRICES": args.model, "ANTHROPIC_API_KEY": "sk-test-never-a-real-key"}.items():
        monkeypatch.setenv(k, v)
    paths = []

    def handler(request):
        paths.append(request.url.path)
        if "count_tokens" in request.url.path:
            assert json.loads(request.content)["output_config"]["format"]["type"] == "json_schema"
            return httpx2.Response(200, json={"input_tokens": 3000})
        return httpx2.Response(200, json={"id": args.model, "type": "model", "display_name": "x", "created_at": "2026-01-01T00:00:00Z"})

    client = anthropic.Anthropic(api_key="sk-test-never-a-real-key", max_retries=0, http_client=httpx2.Client(transport=httpx2.MockTransport(handler)))
    r = paid.ready(args, client)
    assert r["requests"] == 49 and r["input_tokens"] == 147000 and r["ready"]
    assert set(paths) == {f"/v1/models/{args.model}", "/v1/messages/count_tokens"}


def test_paid_commands_refuse_without_a_key_or_consent(args, monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    with pytest.raises(SystemExit, match="credentials"):
        paid.probe(args)
    with pytest.raises(SystemExit, match="credentials"):
        paid.ready(args)
    args.yes_spend = False
    with pytest.raises(SystemExit, match="Nothing was sent"):
        paid.probe(args)
