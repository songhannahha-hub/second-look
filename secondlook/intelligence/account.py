"""One spending record shared by every service and every run on this machine.

Sessions, days, restarts and separate databases can't raise these limits. The preview and the
evaluation each have a lifetime budget of their own, and one ceiling covers both. A call reserves
its worst case here before anything is sent.

This is a guard inside the application. Set a limit in the provider's console as well: deleting
the file, or using another machine, starts a new record.
"""

import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# Micro-USD. The ceiling is deliberately below the balance the owner reported on 28 December 2026.
DEFAULTS = {"preview": 1_000_000, "evaluation": 1_500_000, "total": 2_500_000}
NAMES = {"preview": "SL_AI_LIFETIME_MICRO", "evaluation": "SL_AI_EVAL_MICRO", "total": "SL_AI_TOTAL_MICRO"}


class Exceeded(Exception):
    pass


def shared():
    """Where real spending is recorded, whichever folder a service was started from."""
    return Path(os.getenv("SL_AI_LEDGER") or ROOT / ".local/ai-account.sqlite")


class Account:
    def __init__(self, path, purpose="preview", limits=None, strict=True):
        """Without strict, only limits that are set explicitly apply. For mock providers."""
        self.path, self.purpose = Path(path), purpose
        self.path.parent.mkdir(parents=True, exist_ok=True)
        given = {k: os.getenv(NAMES[k]) for k in DEFAULTS}
        self.limits = {
            k: int(given[k]) if given[k] else v if strict else None for k, v in DEFAULTS.items()
        } | (limits or {})
        with closing(self.connect()) as db:
            db.execute(
                """CREATE TABLE IF NOT EXISTS spend(id INTEGER PRIMARY KEY, purpose TEXT, at TEXT, model TEXT,
                role TEXT, cost INTEGER NOT NULL, state TEXT NOT NULL)"""
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=10, isolation_level=None)

    def reserve(self, model, role, ceiling):
        """Hold the worst case, or refuse. One transaction, so parallel calls can't both fit."""
        with closing(self.connect()) as db:
            db.execute("BEGIN IMMEDIATE")
            mine, everything = db.execute(
                "SELECT coalesce(sum(cost) FILTER(WHERE purpose=?),0), coalesce(sum(cost),0) FROM spend",
                (self.purpose,),
            ).fetchone()
            own, both = self.limits[self.purpose], self.limits["total"]
            if (own is not None and mine + ceiling > own) or (both is not None and everything + ceiling > both):
                db.execute("ROLLBACK")
                raise Exceeded()
            n = db.execute(
                "INSERT INTO spend(purpose,at,model,role,cost,state) VALUES (?,?,?,?,?,'held')",
                (self.purpose, datetime.now(UTC).isoformat(), model, role, ceiling),
            ).lastrowid
            db.execute("COMMIT")
        return n

    def settle(self, n, cost, state="settled"):
        with closing(self.connect()) as db:
            db.execute("UPDATE spend SET cost=?,state=? WHERE id=?", (cost, state, n))

    def summary(self):
        with closing(self.connect()) as db:
            rows = {
                p: (settled, held)
                for p, settled, held in db.execute(
                    """SELECT purpose, coalesce(sum(cost) FILTER(WHERE state!='held'),0),
                    coalesce(sum(cost) FILTER(WHERE state='held'),0) FROM spend GROUP BY purpose"""
                )
            }
        out = {}
        for k in ("preview", "evaluation"):
            settled, held = rows.get(k, (0, 0))
            out[k] = {"limit": self.limits[k], "spent": settled, "held": held}
        out["total"] = {"limit": self.limits["total"], "spent": sum(v["spent"] for v in out.values()), "held": sum(v["held"] for v in out.values())}
        for v in out.values():
            v["remaining"] = None if v["limit"] is None else max(0, v["limit"] - v["spent"] - v["held"])
        # What this service may still use: its own budget, or less if the ceiling is nearer.
        left = [v for v in (out[self.purpose]["remaining"], out["total"]["remaining"]) if v is not None]
        out["available"] = min(left) if left else None
        return out
