"""Local holds behind an explicit approval. Seed files are never written.

An approval is a yes to an exact conversation, reading, transfer status, stock
position, policy and plan. ``apply`` recomputes the whole decision inside one
write transaction and compares it, so the gap between "looked fine" and "saved"
is closed rather than assumed:

    BEGIN IMMEDIATE      other writers wait here
      recompute the decision from current messages, situation and holds
      every bound part still equal?  no -> refuse, and say which part moved
      write the holds
    COMMIT
"""

from __future__ import annotations

import json
import sqlite3
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .capacity import Inventory
from .domain import Extraction, Message, OrderThread, ProductCard, Record, Situation, digest
from .policy import ClarificationPolicy
from .service import Decision, Extractor, ReviewSnapshot, review

SCHEMA = """
CREATE TABLE IF NOT EXISTS case_state (case_id TEXT PRIMARY KEY, version INTEGER NOT NULL, thread TEXT NOT NULL,
  situation TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reading (conversation TEXT, extractor TEXT, body TEXT NOT NULL,
  PRIMARY KEY (conversation, extractor));
CREATE TABLE IF NOT EXISTS approval (approval_id TEXT PRIMARY KEY, at TEXT NOT NULL, approver TEXT NOT NULL,
  case_id TEXT NOT NULL, extractor TEXT NOT NULL, policy TEXT NOT NULL, binding TEXT NOT NULL, plan TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS hold (hold_id TEXT PRIMARY KEY, at TEXT NOT NULL, case_id TEXT NOT NULL,
  approval_id TEXT UNIQUE, idempotency_key TEXT NOT NULL UNIQUE, style TEXT NOT NULL, size TEXT NOT NULL,
  hub1_packs INTEGER NOT NULL CHECK (hub1_packs >= 0), hub2_packs INTEGER NOT NULL CHECK (hub2_packs >= 0));
CREATE TABLE IF NOT EXISTS hold_release (hold_id TEXT PRIMARY KEY REFERENCES hold, at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS event (seq INTEGER PRIMARY KEY, at TEXT NOT NULL, case_id TEXT NOT NULL,
  what TEXT NOT NULL, detail TEXT NOT NULL);
"""
APPEND_ONLY = ("approval", "hold", "hold_release", "event")


class Refused(Exception):
    """Nothing was written. ``code`` is stable; ``message`` is for the operator."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code, self.message = code, message


class Hold(Record):
    hold_id: str
    case_id: str
    approval_id: str | None
    style: str
    size: str
    hub1_packs: int
    hub2_packs: int
    replayed: bool = False


class Sandbox:
    def __init__(
        self, path: str | Path, inventory: Inventory, extractors: dict[str, Extractor],
        clock: Callable[[], str] = lambda: datetime.now(UTC).isoformat(timespec="seconds"),
    ):  # fmt: skip
        if str(path) != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, isolation_level=None, check_same_thread=False, timeout=15)
        self.db.row_factory = sqlite3.Row
        self.inventory, self.extractors, self.clock = inventory, extractors, clock
        self._lock = threading.RLock()
        self._read_lock = threading.Lock()
        self.db.executescript(SCHEMA)
        for t in APPEND_ONLY:
            for verb in ("UPDATE", "DELETE"):
                self.db.execute(
                    f"CREATE TRIGGER IF NOT EXISTS {t}_no_{verb.lower()} BEFORE {verb} ON {t} "
                    f"BEGIN SELECT RAISE(ABORT, '{t} is append-only'); END"
                )

    # ------------------------------------------------------------ the case file

    def open_case(self, case_id: str, thread: OrderThread, situation: Situation) -> None:
        """Create or replace a case. Holds and history are untouched."""
        with self._tx():
            row = self._row("SELECT version FROM case_state WHERE case_id=?", case_id)
            self._save(case_id, (row["version"] if row else 0) + 1, thread, situation)
            self._log(case_id, "opened", {})

    def case(self, case_id: str) -> tuple[int, OrderThread, Situation]:
        row = self._row("SELECT * FROM case_state WHERE case_id=?", case_id)
        if row is None:
            raise Refused("NO_CASE", "There is no such case.")
        return row["version"], OrderThread.model_validate_json(row["thread"]), Situation.model_validate_json(row["situation"])

    def add_message(self, case_id: str, role: str, text: str) -> None:
        with self._tx():
            v, thread, sit = self.case(case_id)
            n = 1 + max((int(m.id[1:]) for m in thread.messages if m.id[1:].isdigit()), default=0)
            msg = Message(id=f"m{n}", role=role, text=text)  # type: ignore[arg-type]
            self._save(case_id, v + 1, OrderThread(card=thread.card, messages=(*thread.messages, msg)), sit)
            self._log(case_id, "message_added", {"id": msg.id, "role": role})

    def set_situation(self, case_id: str, situation: Situation) -> None:
        with self._tx():
            v, thread, old = self.case(case_id)
            if old != situation:
                self._save(case_id, v + 1, thread, situation)
                self._log(case_id, "situation_changed", {"from": old.model_dump(), "to": situation.model_dump()})

    # --------------------------------------------------------------- decisions

    def decide(
        self, case_id: str, extractor: str, policy: ClarificationPolicy = "outcome_aware", explain: bool = False
    ) -> Decision:
        """Read-only with respect to stock, holds and the case."""
        _, thread, _ = self.case(case_id)
        with self._read_lock:
            self._reading(thread, extractor)  # any model call happens here, outside a transaction
        return self._decide(case_id, extractor, policy, explain)

    def _decide(self, case_id: str, extractor: str, policy: ClarificationPolicy, explain: bool = False) -> Decision:
        version, thread, situation = self.case(case_id)
        reader = self._cache_name(extractor)
        row = self._row("SELECT body FROM reading WHERE conversation=? AND extractor=?", digest(thread), reader)
        if row is None:
            raise Refused("CHANGED", "The conversation changed, so it has to be read again.")
        # Both tables are append-only. Even a hold followed by its release moves
        # this revision forward, but another product's reservations do not.
        changes = self._row(
            "SELECT count(*) + count(r.hold_id) AS revision FROM hold h "
            "LEFT JOIN hold_release r USING (hold_id) WHERE h.style=? AND h.size=?",
            thread.card.style, thread.card.size,
        )
        snapshot = ReviewSnapshot(case_id=case_id, case_revision=version, stock_revision=changes["revision"], reader=reader)
        decision = review(
            thread, situation, self.inventory, Extraction.model_validate_json(row["body"]), extractor, policy,
            self._held(thread.card, exclude=case_id), explain,
        )  # fmt: skip
        return decision.model_copy(update={"snapshot": snapshot})

    def _cache_name(self, extractor: str) -> str:
        reader = self.extractors.get(extractor)
        if reader is None:
            raise Refused("EXTRACTOR_OFF", f"'{extractor}' is not switched on in this session.")
        return digest(reader.manifest()) if hasattr(reader, "manifest") else extractor

    def _reading(self, thread: OrderThread, extractor: str) -> Extraction:
        """One reading per distinct conversation. Changing the transfer status or
        a hold never calls a model again."""
        key = digest(thread)
        cache = self._cache_name(extractor)
        if row := self._row("SELECT body FROM reading WHERE conversation=? AND extractor=?", key, cache):
            return Extraction.model_validate_json(row["body"])
        ex = self.extractors[extractor](thread)
        with self._tx():
            self.db.execute("INSERT OR IGNORE INTO reading VALUES (?,?,?)", (key, cache, ex.model_dump_json()))
        return ex

    # ------------------------------------------------------- approve and apply

    def approve(self, case_id: str, extractor: str, policy: ClarificationPolicy, token: str, approver: str) -> str:
        """Record a yes to the decision the operator was shown (``token``)."""
        if not approver.strip():
            raise Refused("APPROVER_REQUIRED", "Enter the name of the person approving this.")
        with self._tx():
            d = self._decide(case_id, extractor, policy)
            if token != approval_token(d):
                raise Refused("CHANGED", "Something changed since this was shown. Review it again.")
            if not d.can_approve or d.plan is None:
                raise Refused("NOT_APPROVABLE", "This decision has no plan that can be approved.")
            if self.active_hold(case_id):
                raise Refused("ALREADY_HELD", "This case already holds stock. Release it first.")
            n = self._row("SELECT count(*) AS n FROM approval")["n"]
            aid = "apr_" + digest([token, approver, n])[:10]
            self.db.execute(
                "INSERT INTO approval VALUES (?,?,?,?,?,?,?,?)",
                (aid, self.clock(), approver, case_id, extractor, policy, json.dumps(d.binding), d.plan.model_dump_json()),
            )
            self._log(case_id, "approved", {"approval": aid, "by": approver})
            return aid

    def apply(self, approval_id: str, idempotency_key: str) -> Hold:
        if not idempotency_key.strip():
            raise Refused("KEY_REQUIRED", "An idempotency key is required.")
        case_id = "?"
        try:
            with self._tx():
                if old := self._row("SELECT * FROM hold WHERE idempotency_key=?", idempotency_key):
                    if old["approval_id"] != approval_id:
                        raise Refused("KEY_REUSED", "This key was already used for a different approval.")
                    return _hold(old, replayed=True)
                a = self._row("SELECT * FROM approval WHERE approval_id=?", approval_id)
                if a is None:
                    raise Refused("NO_APPROVAL", "There is no such approval.")
                case_id = a["case_id"]
                if self._row("SELECT 1 FROM hold WHERE approval_id=?", approval_id):
                    raise Refused("APPROVAL_USED", "This approval was already used.")
                if self.active_hold(case_id):
                    raise Refused("ALREADY_HELD", "This case already holds stock. Release it first.")
                approved = json.loads(a["binding"])
                _, thread, _ = self.case(case_id)
                if digest(thread) != approved["conversation"]:
                    raise Refused("STALE", "The conversation changed after approval. Review it again.")
                now = self._decide(case_id, a["extractor"], a["policy"])
                # Decisions recorded before revision tracking also need a fresh review.
                current = now.binding
                moved = [part for part in current if part not in approved or current[part] != approved[part]]
                if moved or not now.can_approve or now.plan is None:
                    raise Refused("STALE", f"Changed after approval: {', '.join(moved) or 'decision'}. Review it again.")
                row = self._write_hold(case_id, approval_id, idempotency_key, thread.card, now.plan.hub1_packs, now.plan.hub2_packs)
                self._log(case_id, "held", {"hold": row["hold_id"], "approval": approval_id})
                return _hold(row)
        except Refused as r:
            with self._lock:
                self._log(case_id, "refused", {"code": r.code, "message": r.message})
            raise

    def competing_hold(self, card: ProductCard, hub1_packs: int, hub2_packs: int, key: str) -> Hold:
        """Another order taking stock first. Used by the demo and the race test."""
        with self._tx():
            if not key.strip():
                raise Refused("KEY_REQUIRED", "An idempotency key is required.")
            if old := self._row("SELECT * FROM hold WHERE idempotency_key=?", key):
                request = (card.style, card.size, hub1_packs, hub2_packs)
                if old["approval_id"] is not None or request != (
                    old["style"], old["size"], old["hub1_packs"], old["hub2_packs"]
                ):
                    raise Refused("KEY_REUSED", "This key was already used for another reservation.")
                return _hold(old, replayed=True)
            if min(hub1_packs, hub2_packs) < 0 or hub1_packs + hub2_packs == 0:
                raise Refused("BAD_HOLD", "Hold at least one pack.")
            cap = self.inventory.capacity(card, 0, self._held(card))
            if hub1_packs > cap.hub1 or hub2_packs > cap.hub2:
                raise Refused("NOT_ENOUGH", f"Only {cap.hub1} and {cap.hub2} packs are free.")
            row = self._write_hold("another-order", None, key, card, hub1_packs, hub2_packs)
            self._log("another-order", "held", {"hold": row["hold_id"]})
            return _hold(row)

    def release(self, hold_id: str) -> None:
        with self._tx():
            row = self._row("SELECT * FROM hold WHERE hold_id=?", hold_id)
            if row is None:
                raise Refused("NO_HOLD", "There is no such hold.")
            if self._row("SELECT 1 FROM hold_release WHERE hold_id=?", hold_id):
                raise Refused("ALREADY_RELEASED", "This hold was already released.")
            self.db.execute("INSERT INTO hold_release VALUES (?,?)", (hold_id, self.clock()))
            self._log(row["case_id"], "released", {"hold": hold_id})

    def release_all(self) -> int:
        """Reset. Adds releases; it does not erase what happened."""
        with self._tx():
            ids = [r["hold_id"] for r in self._active()]
            for h in ids:
                self.db.execute("INSERT INTO hold_release VALUES (?,?)", (h, self.clock()))
            self.db.execute("UPDATE case_state SET version = version + 1")
            self._log("*", "reset", {"released": len(ids)})
            return len(ids)

    # ----------------------------------------------------------------- reading

    def active_hold(self, case_id: str) -> dict[str, Any] | None:
        row = next((r for r in self._active() if r["case_id"] == case_id), None)
        if row is None:
            return None
        version, thread, _ = self.case(case_id)
        a = self._row("SELECT binding FROM approval WHERE approval_id=?", row["approval_id"])
        approved = json.loads(a["binding"])
        outdated = approved.get("case_revision") != version or approved["conversation"] != digest(thread)
        return {**_hold(row).model_dump(), "outdated": outdated}

    def other_holds(self, card: ProductCard, case_id: str) -> dict[int, int]:
        return self._held(card, exclude=case_id)

    def events(self, case_id: str | None = None) -> list[dict[str, Any]]:
        with self._lock:
            rows = self.db.execute("SELECT * FROM event ORDER BY seq").fetchall()
        return [{**dict(r), "detail": json.loads(r["detail"])} for r in rows if case_id in (None, r["case_id"]) or r["case_id"] in ("*", "another-order")]

    # ---------------------------------------------------------------- plumbing

    def _active(self) -> list[sqlite3.Row]:
        with self._lock:
            return self.db.execute("SELECT * FROM hold WHERE hold_id NOT IN (SELECT hold_id FROM hold_release) ORDER BY at").fetchall()

    def _held(self, card: ProductCard, exclude: str | None = None) -> dict[int, int]:
        """Packs held per hub. A case never competes with its own hold."""
        mine = [r for r in self._active() if (r["style"], r["size"]) == (card.style, card.size) and r["case_id"] != exclude]
        return {1: sum(r["hub1_packs"] for r in mine), 2: sum(r["hub2_packs"] for r in mine)}

    def _write_hold(self, case_id: str, approval_id: str | None, key: str, card: ProductCard, h1: int, h2: int) -> sqlite3.Row:
        hid = "hold_" + digest([key, case_id])[:10]
        self.db.execute("INSERT INTO hold VALUES (?,?,?,?,?,?,?,?,?)",
                        (hid, self.clock(), case_id, approval_id, key, card.style, card.size, h1, h2))  # fmt: skip
        return self._row("SELECT * FROM hold WHERE hold_id=?", hid)

    def _save(self, case_id: str, version: int, thread: OrderThread, situation: Situation) -> None:
        self.db.execute("INSERT OR REPLACE INTO case_state VALUES (?,?,?,?)",
                        (case_id, version, thread.model_dump_json(), situation.model_dump_json()))  # fmt: skip

    def _row(self, sql: str, *args: Any) -> Any:
        with self._lock:  # a reader on this connection must not see a half-done write
            return self.db.execute(sql, args).fetchone()

    def _log(self, case_id: str, what: str, detail: dict[str, Any]) -> None:
        self.db.execute("INSERT INTO event (at, case_id, what, detail) VALUES (?,?,?,?)",
                        (self.clock(), case_id, what, json.dumps(detail, ensure_ascii=False)))  # fmt: skip

    def _tx(self) -> _Tx:
        return _Tx(self.db, self._lock)


class _Tx:
    """One write transaction. Any exception leaves nothing behind."""

    def __init__(self, db: sqlite3.Connection, lock: threading.RLock):
        self.db, self.lock = db, lock

    def __enter__(self) -> None:
        self.lock.acquire()
        try:
            self.db.execute("BEGIN IMMEDIATE")
        except BaseException:
            self.lock.release()
            raise

    def __exit__(self, kind: object, *_: object) -> None:
        try:
            self.db.execute("ROLLBACK" if kind else "COMMIT")
        finally:
            self.lock.release()


def approval_token(d: Decision) -> str:
    return digest(d.binding)


def _hold(r: Any, replayed: bool = False) -> Hold:
    return Hold(**{k: r[k] for k in ("hold_id", "case_id", "approval_id", "style", "size", "hub1_packs", "hub2_packs")}, replayed=replayed)
