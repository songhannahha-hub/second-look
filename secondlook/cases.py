"""Example threads the application may open: demo and dev only.

Test inputs are read by ``experiments/`` in batch runs. They are never served
by the app, so nobody can browse them while tuning a prompt.
"""

from __future__ import annotations

import json
from functools import lru_cache

from .capacity import ROOT
from .domain import OrderThread


@lru_cache
def examples() -> dict[str, tuple[str, OrderThread]]:
    out: dict[str, tuple[str, OrderThread]] = {}
    for split in ("demo", "dev"):
        for line in (ROOT / "cases" / f"{split}.jsonl").read_text(encoding="utf-8").splitlines():
            c = json.loads(line)
            out.setdefault(
                c["thread"],
                (split, OrderThread.model_validate({"card": {"style": c["style"], "size": c["size"]}, "messages": c["turns"]})),
            )
    return out
