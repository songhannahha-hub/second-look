"""The two steps before a paid run. Both need the owner's key, and neither is run by tests or CI."""

import json
import os
from pathlib import Path

from secondlook.intelligence.account import Account, shared
from secondlook.intelligence.provider import EFFORT, RATES, ROLES, cause, configured
from secondlook.intelligence.replay import Recorder

READY_LIMIT = 1.30


def captured(args):
    """Every request the selected conversations would send, built offline with the stand-in reader."""
    from evaluation_runner import dataset, replay

    from .run import ordered, providers

    kit, _, inputs, fixtures = args.kit_data
    expected = dataset.read_jsonl(kit / "development_expected.jsonl")
    made = providers(expected, inputs)["perfect_reading"][0]
    out = []

    class Listening(made):
        log = []

        def provider(self, conversation_id):
            p = super().provider(conversation_id)
            inner = p.generate

            def generate(system, data, schema):
                out.append((system, data, schema))
                return inner(system, data, schema)

            p.generate = generate
            return p

    replay.replay_all(ordered(inputs, args.only), fixtures, Listening)
    return out


def ready(args, client=None):
    """Free checks: the key works, the model exists, and exact input tokens for the real requests."""
    import anthropic

    from .run import THINKING, settings

    settings(args)
    client = client or anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"], max_retries=0, timeout=200.0)
    requests = captured(args)
    try:
        model = client.models.retrieve(args.model)
        tokens = sum(
            client.messages.count_tokens(
                model=args.model, system=s, messages=[{"role": "user", "content": d}],
                output_config={"effort": EFFORT, "format": {"type": "json_schema", "schema": x}},
            ).input_tokens
            for s, d, x in requests
        )  # fmt: skip
    except anthropic.APIError as exc:
        raise SystemExit(f"Not ready: {cause(exc)}. Nothing was spent") from None
    inp, out = RATES[args.model]
    cost = [round((tokens * inp + len(requests) * (answer + think) * out) / 1e6, 2) for answer, think in zip((250, 500), THINKING)]
    result = {
        "ready": cost[1] <= READY_LIMIT, "model": model.id, "requests": len(requests), "input_tokens": tokens, "usd_estimate": cost,
        "limit": READY_LIMIT, "note": "Counting is free. It doesn't prove that the reply schema compiles. The probe does",
    }  # fmt: skip
    print(json.dumps(result, indent=2))
    return result


def probe(args, provider=None):
    """One call per job on a synthetic order, so a bad key or schema costs one call and not a run."""
    from secondlook.desk.service import Desk
    from secondlook.intelligence.provider import Failure

    from .run import by_role, claim, commit, settings

    if not args.yes_spend:
        raise SystemExit("Nothing was sent. The probe needs --yes-spend")
    out = Path(args.out)
    if out.exists() and any(out.iterdir()):
        raise SystemExit("The output folder isn't empty")
    if provider is None:
        settings(args)
        if "uncommitted" in commit():
            raise SystemExit("Commit first, so the result can be traced to exact code")
        claim(out, {"probe": commit(), "model": args.model, "run": args.run_number})
        provider = configured()
        account = Account(shared(), "evaluation")
    else:
        account = Account(out / "account.sqlite", "evaluation", strict=False)
    ledger = out / "ledger.sqlite"
    recorder = Recorder(out)
    desk = Desk(str(ledger), provider, session_limit=500_000, daily_limit=500_000, account=account)
    desk.gateway.recorder = recorder
    sid, chat, stopped = desk.start(), "tuan", None
    version = lambda: desk.store.read(sid).version  # noqa: E731
    w = desk.receive(sid, chat, "em đổi 2 bộ trắng sang đen giúp anh, size L hết nha. Phí ship nhiêu?", version(), "probe-customer")
    for name, step in (
        ("reader", lambda: desk.read(sid, chat, w.version, "probe-read-1")),
        ("writer", lambda: desk.write(sid, _job(chat, version()))),
        ("planner and assistant", lambda: desk.ask(sid, chat, "Tiền hàng hiện giờ là bao nhiêu?", version(), "probe-ask-01")),
    ):
        try:
            step()
        except Failure as exc:
            stopped = f"{name}: {exc}"
            break
    seen = {r["role"]: r["code"] for r in recorder.recent}
    result = {
        "ok": stopped is None and all(seen.get(r) == "ok" for r in ROLES), "stopped": stopped, "calls": seen,
        "usd": sum(r["cost"] for r in recorder.recent) / 1e6, "by_role": by_role(ledger), "account": account.summary(),
        "next": "Read every raw reply in calls.jsonl before starting the five conversations",
    }  # fmt: skip
    (out / "report.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return result


def _job(chat, version):
    from secondlook.intelligence.api import Job

    return Job(key="probe-reply-1", expected=version, chat=chat, action="generate")
