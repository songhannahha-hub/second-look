"""Durable local reservations in millionths of a US dollar."""
import sqlite3
from contextlib import closing
from pathlib import Path

LIMIT = 8_000_000


class BudgetExceeded(Exception):
    kind = "budget_blocked"


def reserve(path: Path, key: str, estimate: int, *, retain_full: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS spend (id TEXT PRIMARY KEY, estimate INTEGER, actual INTEGER)")
        # The one-shot experiment never recycles a reservation, even after
        # successful calls. A timeout still owns its entire allowance.
        used = db.execute(
            "SELECT COALESCE(SUM(CASE WHEN ? THEN MAX(estimate,COALESCE(actual,0)) "
            "ELSE COALESCE(actual,estimate) END),0) FROM spend", (retain_full,)
        ).fetchone()[0]
        if estimate <= 0 or used + estimate > LIMIT:
            raise BudgetExceeded("Request exceeds the local $8 budget.")
        try:
            db.execute("INSERT INTO spend VALUES (?,?,NULL)", (key, estimate))
        except sqlite3.IntegrityError as exc:
            raise BudgetExceeded("Duplicate request blocked. Check the existing run and ledger.") from exc


def settle(path: Path, key: str, actual: int) -> None:
    if actual < 0:
        raise ValueError("Invalid cost")
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("UPDATE spend SET actual=? WHERE id=? AND actual IS NULL", (actual, key))
