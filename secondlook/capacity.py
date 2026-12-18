"""Whole packs each hub can assemble. Read-only, deterministic, parameterised.

    free units  = on_hand - qc_hold - open reservations - local holds
    hub packs   = the scarcest component's free units // units per pack

Four tables answer this: variants, components, stock and reservations. Order
history is not needed. ``explain`` additionally joins a handful of reservation
lines, only to say which kind of pack each reservation belongs to.

Components are never pooled across hubs: 10 spare black in hub 1 and 10 spare
navy in hub 2 do not make ten packs anywhere.
"""

from __future__ import annotations

import threading
from pathlib import Path
from typing import Literal

import duckdb

from .domain import ProductCard, Record, digest

ROOT = Path(__file__).resolve().parent.parent
TABLES_USED = ("variants", "components", "stock", "reservations")
Scale = Literal["mini", "full"]


class ComponentStock(Record):
    hub: int
    sku: int
    color: str
    on_hand: int
    qc_hold: int
    reserved: int
    local_hold: int
    free: int
    per_pack: int
    revision: int
    reserved_by: dict[str, int] | None = None


class Capacity(Record):
    offer_id: int
    hub1: int
    hub2: int
    components: tuple[ComponentStock, ...]

    @property
    def total(self) -> int:
        return self.hub1 + self.hub2

    @property
    def stock_version(self) -> str:
        """Changes whenever any number behind the capacity changes."""
        return digest([c.model_dump(exclude={"reserved_by"}) for c in self.components])


class UnknownProduct(ValueError):
    pass


class Inventory:
    """Opens one immutable snapshot. Accepts a scale name, never a path."""

    def __init__(self, scale: Scale = "mini"):
        if scale not in ("mini", "full"):
            raise ValueError("scale must be 'mini' or 'full'")
        self.scale = scale
        self._dir = ROOT / scale
        self._db = duckdb.connect()
        self._lock = threading.Lock()  # one DuckDB connection, several web threads
        for t in (*TABLES_USED, "lines"):
            path = str(self._dir / f"{t}.parquet").replace("'", "''")
            self._db.execute(f"CREATE VIEW {t} AS SELECT * FROM read_parquet('{path}')")

    def _rows(self, sql: str, args: list) -> list[tuple]:
        with self._lock:
            return self._db.execute(sql, args).fetchall()

    def capacity(
        self, card: ProductCard, extra_hold_hub2: int = 0, sandbox_holds: dict[int, int] | None = None,
        explain: bool = False,
    ) -> Capacity:  # fmt: skip
        """``sandbox_holds`` maps hub -> packs already held locally by approvals."""
        if extra_hold_hub2 < 0 or any(v < 0 for v in (sandbox_holds or {}).values()):
            raise ValueError("holds cannot be negative")
        rows = self._rows(_COMPONENTS_SQL, [int(card.style[3:]), card.size])
        if len({r[0] for r in rows}) != 1 or len(rows) != 6:
            raise UnknownProduct(f"no mixed three-pack is defined for {card.style} {card.size}")
        detail = self._reserved_by(card) if explain else {}
        comps = []
        for offer, per_pack, hub, sku, color, on_hand, qc, reserved, rev in rows:
            local = (extra_hold_hub2 if hub == 2 else 0) + (sandbox_holds or {}).get(hub, 0) * per_pack
            comps.append(
                ComponentStock(
                    hub=hub, sku=sku, color=color, on_hand=on_hand, qc_hold=qc, reserved=reserved,
                    local_hold=local, free=on_hand - qc - reserved - local, per_pack=per_pack, revision=rev,
                    reserved_by=detail.get((hub, sku), {}) if explain else None,
                )
            )  # fmt: skip
        packs = {h: max(0, min(c.free // c.per_pack for c in comps if c.hub == h)) for h in (1, 2)}
        return Capacity(offer_id=rows[0][0], hub1=packs[1], hub2=packs[2], components=tuple(comps))

    def _reserved_by(self, card: ProductCard) -> dict[tuple[int, int], dict[str, int]]:
        out: dict[tuple[int, int], dict[str, int]] = {}
        for hub, sku, kind, units in self._rows(_EXPLAIN_SQL, [int(card.style[3:]), card.size]):
            out.setdefault((hub, sku), {})[kind] = units
        return out


# The offer is found by what it contains, not by its id range: exactly one unit
# of each of the three colors of this style and size, and nothing else.
_COMPONENTS_SQL = """
WITH wanted AS (SELECT sku, color FROM variants WHERE style_id = ? AND size_code = ?),
offer AS (
  SELECT c.offer_id FROM components c LEFT JOIN wanted w USING (sku)
  WHERE c.offer_id IN (SELECT offer_id FROM components JOIN wanted USING (sku))
  GROUP BY c.offer_id
  HAVING count(*) = 3 AND count(w.sku) = 3 AND count(DISTINCT w.color) = 3 AND max(c.units) = 1),
held AS (SELECT hub, sku, sum(reserved) AS units FROM reservations
         WHERE sku IN (SELECT sku FROM wanted) AND hub IN (1, 2) GROUP BY ALL)
SELECT offer_id, c.units, s.hub, s.sku, w.color, s.on_hand, s.qc_hold, coalesce(h.units, 0)::INT, s.revision
FROM offer JOIN components c USING (offer_id) JOIN wanted w USING (sku) JOIN stock s USING (sku)
LEFT JOIN held h USING (hub, sku)
WHERE s.hub IN (1, 2) ORDER BY s.hub, s.sku
"""

_EXPLAIN_SQL = """
WITH wanted AS (SELECT sku FROM variants WHERE style_id = ? AND size_code = ?),
kinds AS (SELECT offer_id, CASE WHEN count(*) = 3 THEN 'mixed three-packs'
            WHEN max(units) = 3 THEN 'solid three-packs' ELSE 'singles' END AS kind
          FROM components GROUP BY offer_id)
SELECT r.hub, r.sku, k.kind, sum(r.reserved)::INT
FROM reservations r JOIN lines l USING (line_id) JOIN kinds k USING (offer_id)
WHERE r.sku IN (SELECT sku FROM wanted) AND r.hub IN (1, 2) GROUP BY ALL ORDER BY ALL
"""
