"""The supplied lexical SQL, run unchanged from its own file.

It returns fields without saying which words support them, so its result can be
compared but never approved.
"""

from __future__ import annotations

import json
import tempfile
from pathlib import Path

import duckdb

from ..domain import Extraction, OrderThread

SQL = Path(__file__).resolve().parents[2] / "conversation_baseline.sql"


def extract(thread: OrderThread) -> Extraction:
    row = {"case_id": "x", "turns": [m.model_dump() for m in thread.messages]}
    with tempfile.TemporaryDirectory() as tmp, duckdb.connect() as db:
        f = Path(tmp) / "one.jsonl"
        f.write_text(json.dumps(row, ensure_ascii=False), encoding="utf-8")
        db.execute("CREATE TEMP TABLE inputs AS FROM read_json_auto(?, format='newline_delimited')", [str(f)])
        db.execute(SQL.read_text(encoding="utf-8"))
        packs, gate, receipt = db.execute("SELECT packs, gate, receipt FROM extracted").fetchall()[0]
    # The SQL reports a missing quantity as gate 'ok' and leaves routing to ask.
    return Extraction(
        packs=packs, gate=gate, receipt=receipt, cites_evidence=False,
        reasons=("Matched phrases across all buyer messages at once, ignoring order and who was answering what.",),
    )  # fmt: skip
