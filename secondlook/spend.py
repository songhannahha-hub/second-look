"""Durable local reservations in millionths of a US dollar."""
import sqlite3
from contextlib import closing
from pathlib import Path

LIMIT = 8_000_000


class BudgetExceeded(Exception):
    kind = "budget_blocked"


def reserve(path: Path, key: str, estimate: int) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE IF NOT EXISTS spend (id TEXT PRIMARY KEY, estimate INTEGER, actual INTEGER)")
        used = db.execute("SELECT COALESCE(SUM(COALESCE(actual, estimate)),0) FROM spend").fetchone()[0]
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
