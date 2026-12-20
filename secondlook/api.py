"""Local HTTP API and page. A thin layer: every answer comes from ``Sandbox``."""

from __future__ import annotations

import json
import os
from functools import lru_cache
from uuid import uuid4
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import __version__
from .capacity import ROOT, TABLES_USED, Inventory, Scale, UnknownProduct
from .cases import examples
from .domain import Message, OrderThread, ProductCard, Record, Role, Situation
from .extract import rules, sql_baseline
from .policy import ClarificationPolicy, World, blocked
from .sandbox import Refused, Sandbox, approval_token
from .service import Decision, review

WEB = Path(__file__).parent / "web"
START = Situation(transfer="confirmed")


class NewCase(Record):
    example: str | None = None
    card: ProductCard | None = None
    text: str | None = Field(default=None, max_length=2000)


class NewMessage(Record):
    role: Role
    text: str = Field(min_length=1, max_length=2000)


class Approve(Record):
    reader: str
    policy: ClarificationPolicy
    token: str
    approver: str = Field(max_length=80)


class Apply(Record):
    approval_id: str
    idempotency_key: str = Field(min_length=1, max_length=80)


class Competing(Record):
    hub1_packs: int = Field(ge=0, le=100_000)
    hub2_packs: int = Field(ge=0, le=100_000)
    idempotency_key: str = Field(min_length=1, max_length=80)


def create_app(db: str | Path | None = None, scale: Scale | None = None, claude_http: Any = None, *,
               demo_host: str | None = None, inventory: Inventory | None = None) -> FastAPI:
    app = FastAPI(title="Second Look", version=__version__, docs_url=None if demo_host else "/api/docs",
                  redoc_url=None, openapi_url=None if demo_host else "/api/openapi.json")
    # Local tool: refuse other host names so a web page cannot reach it by DNS tricks.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=[demo_host] if demo_host else ["127.0.0.1", "localhost", "testserver"])

    readers: dict[str, Any] = {"rules": rules.extract, "sql": sql_baseline.extract}
    claude = None
    if not demo_host and os.environ.get("SECOND_LOOK_LIVE") == "1" and os.environ.get("ANTHROPIC_API_KEY"):
        from .extract.claude import ClaudeExtractor

        claude = ClaudeExtractor(max_requests=int(os.environ.get("SECOND_LOOK_MAX_REQUESTS", "5")),
                                 trace_dir=ROOT / ".local" / "traces", http_client=claude_http)  # fmt: skip
        readers["claude"] = claude

    box = Sandbox(db or ROOT / ".local" / "sandbox.sqlite", inventory or Inventory(scale or os.environ.get("SECOND_LOOK_SCALE", "mini")), readers)  # type: ignore[arg-type]
    app.state.box = box

    @app.exception_handler(Refused)
    async def refused(_: Request, e: Refused) -> JSONResponse:
        return JSONResponse({"code": e.code, "message": e.message}, 404 if e.code == "NO_CASE" else 409)

    @app.exception_handler(UnknownProduct)
    async def unknown(_: Request, e: UnknownProduct) -> JSONResponse:
        return JSONResponse({"code": "UNKNOWN_PRODUCT", "message": str(e)}, 422)

    @app.get("/api/queue")
    @lru_cache(maxsize=1)
    def queue() -> list[dict]:
        """Initial snapshots, independent of draft edits or holds."""
        return [{"id": k, "action": review(t, START, box.inventory, rules.extract(t), "rules").action}
                for k, (_, t) in examples().items()]

    @app.get("/api/session")
    def session() -> dict[str, Any]:
        return {
            "scale": box.inventory.scale, "tables_used": TABLES_USED,
            "claude": {"on": claude is not None, "model": claude.model if claude else None,
                       "requests_left": claude.max_requests - claude.requests if claude else 0},
            "examples": [{"id": k, "split": s, "card": t.card.model_dump(), "first": t.messages[0].text} for k, (s, t) in examples().items()],
        }  # fmt: skip

    @app.post("/api/cases")
    def open_case(body: NewCase) -> dict[str, str]:
        if body.example:
            if body.example not in examples():
                raise Refused("NO_CASE", "There is no such example.")
            box.open_case(body.example, examples()[body.example][1], START)
            return {"case_id": body.example}
        if not body.card or not body.text or not body.text.strip():
            raise Refused("INCOMPLETE", "Enter the buyer's first message and choose a product.")
        box.inventory.capacity(body.card)  # rejects unknown products before saving
        n = uuid4().hex[:12]
        box.open_case(f"new-{n}", OrderThread(card=body.card, messages=(Message(id="m1", role="buyer", text=body.text),)), START)
        return {"case_id": f"new-{n}"}

    @app.get("/api/cases/{case_id}")
    def view(case_id: str, reader: str = "rules", policy: ClarificationPolicy = "outcome_aware") -> Any:
        try:
            d = box.decide(case_id, reader, policy, explain=True)
        except Exception as e:
            if type(e).__name__ in ("ModelProblem", "BudgetExceeded"):
                # Never fall back to rules here: the operator asked for Claude.
                return JSONResponse({"code": "CLAUDE_FAILED", "message": f"Claude did not return a usable reading: {e}"}, 502)
            raise
        version, thread, _ = box.case(case_id)
        alternatives = []
        held = box.other_holds(thread.card, case_id)
        for status, extra in [("confirmed", 0), ("pending", 0), ("closed", 0), ("closed", 20)]:
            situation = Situation(transfer=status, extra_hold_hub2=extra)
            alt = review(d.thread, situation, box.inventory, d.extraction, reader, policy, held)
            alternatives.append({"situation": situation, "action": alt.action,
                                 "available": alt.capacity.hub1 + alt.capacity.hub2})
        compare = []
        combos = [("sql", "outcome_aware"), *((r, p) for r in ("rules", reader) for p in ("ask_if_missing", "ask_if_short", "outcome_aware"))]
        for r, p in dict.fromkeys(combos):
            o = box.decide(case_id, r, p)  # type: ignore[arg-type]
            compare.append({"reader": r, "policy": p, "action": o.action, "packs": o.extraction.packs, "receipt": o.extraction.receipt})
        return {
            "case_id": case_id, "version": version, "decision": d.model_dump(mode="json"), "binding": d.binding,
            "token": approval_token(d), "hold": box.active_hold(case_id), "other_holds": box.other_holds(thread.card, case_id),
            "alternatives": alternatives, "compare": compare, "answers": _answers(d), "events": box.events(case_id)[-30:],
        }  # fmt: skip

    @app.post("/api/start")
    def start() -> dict:
        """Open the default case and load the desk in a single round trip."""
        open_case(NewCase(example="T02"))
        data = session()
        actions = {r["id"]: r["action"] for r in queue()}
        for row in data["examples"]:
            row["action"] = actions[row["id"]]
        return {"session": data, "view": view("T02")}

    @app.post("/api/cases/{case_id}/messages")
    def add(case_id: str, body: NewMessage) -> dict[str, bool]:
        box.add_message(case_id, body.role, body.text.strip() or "?")
        return {"ok": True}

    @app.put("/api/cases/{case_id}/situation")
    def situation(case_id: str, body: Situation) -> dict[str, bool]:
        box.set_situation(case_id, body)
        return {"ok": True}

    @app.post("/api/cases/{case_id}/approve")
    def approve(case_id: str, body: Approve) -> dict[str, str]:
        return {"approval_id": box.approve(case_id, body.reader, body.policy, body.token, body.approver)}

    @app.post("/api/apply")
    def apply(body: Apply) -> Any:
        return box.apply(body.approval_id, body.idempotency_key)

    @app.post("/api/cases/{case_id}/competing-hold")
    def competing(case_id: str, body: Competing) -> Any:
        return box.competing_hold(box.case(case_id)[1].card, body.hub1_packs, body.hub2_packs, body.idempotency_key)

    @app.post("/api/holds/{hold_id}/release")
    def release(hold_id: str) -> dict[str, bool]:
        box.release(hold_id)
        return {"ok": True}

    @app.post("/api/reset")
    def reset() -> dict[str, int]:
        return {"released": box.release_all()}

    @app.get("/api/results")
    def results() -> dict[str, Any]:
        """Saved runs. A split may have several folders, e.g. test and test-claude."""
        out: dict[str, Any] = {}
        for split in ("dev", "test"):
            for d in sorted((ROOT / "reports" / "results").glob(f"{split}*")):
                score, man = (json.loads((d / f).read_text()) for f in ("scores.json", "manifest.json"))
                for v in score["results"].values():
                    v.pop("per_conversation", None)
                if split not in out:
                    out[split] = {**score, **{k: man[k] for k in ("created", "conversations", "scenarios")}}
                else:
                    if not man.get("claude"):
                        continue
                    meta = man["claude"]
                    name = meta["model"] + " · " + meta["prompt_and_schema"][:8]
                    dest = out[split]
                    dest.setdefault("models", {})[name] = score["usage"]
                    dest["fields_correct"][name] = score["fields_correct"]["claude"]
                    dest["latency"][name] = score["latency"].get("claude")
                    dest["results"].update({k.replace("claude/", name + "/", 1): v
                                            for k, v in score["results"].items() if k.startswith("claude/")})
        return out

    @app.get("/")
    def page() -> FileResponse:
        return FileResponse(WEB / "index.html")

    app.mount("/web", StaticFiles(directory=WEB), name="web")
    return app




def _answers(d: Decision) -> list[dict[str, Any]]:
    """For an open delivery question: what each reply would allow."""
    if d.extraction.receipt != "unknown" or d.extraction.gate != "ok" or d.action == "human_review":
        return []
    out = []
    for reply, receipt in (("yes", "many"), ("no", "one")):
        ways = {}
        for transfer in ("confirmed", "closed") if d.situation.transfer == "pending" else (d.situation.transfer,):
            w = World(receipt=receipt, transfer=transfer)  # type: ignore[arg-type]
            ways[transfer] = [o.plan.model_dump() for o in d.options if blocked(o.plan, w) is None]
        out.append({"reply": reply, "allows": ways})
    return out
