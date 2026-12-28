"""The fictional shop and its customers. Every name, price, quantity and message is invented."""

import json
from datetime import UTC, date, datetime, timedelta, timezone
from functools import cache
from pathlib import Path

from ..commerce.commands import Command
from ..commerce.engine import transition
from ..commerce.models import (
    Courier,
    Merchant,
    Price,
    Product,
    Shop,
    Stock,
    Variant,
    Warehouse,
    Workshop,
    Workspace,
)
from ..intelligence.reader import read
from .prepared import Prepared

LOCAL = timezone(timedelta(hours=7))
HERE = Path(__file__).parent


def shop():
    products = {
        "cotton": Product(name="Bộ thun cotton", name_en="Cotton set", unit="bộ", price=Price(retail=120000, wholesale=105000, threshold=10)),
        "polo": Product(name="Áo polo", name_en="Polo shirt", unit="cái", price=Price(retail=95000, wholesale=82000, threshold=20)),
        "shorts": Product(name="Quần short kaki", name_en="Khaki shorts", unit="cái", price=Price(retail=110000, wholesale=95000, threshold=20)),
    }
    shelf = {
        ("cotton", "black"): (14, 20, 9), ("cotton", "white"): (12, 6, 11), ("cotton", "beige"): (10, 8, 5),
        ("polo", "black"): (22, 25, 18), ("polo", "white"): (16, 20, 12), ("polo", "navy"): (14, 34, 10),
        ("shorts", "black"): (15, 18, 9), ("shorts", "beige"): (26, 16, 8), ("shorts", "navy"): (0, 6, 4),
    }  # fmt: skip
    stock = {
        f"{p}-{c}-{z}": Stock(warehouse="shelf", variant=Variant(product=p, color=c, size=z), available=n)
        for (p, c), row in shelf.items()
        for z, n in zip(("M", "L", "XL"), row)
    }
    return Shop(
        merchant=Merchant(
            id="owner",
            name="Nhà Sợi",
            exchange="Shop nhận đổi trong 7 ngày nếu chưa mặc và còn tem",
            exchange_en="We accept exchanges within 7 days if the item is unworn and still has its tag",
        ),
        warehouse=Warehouse(id="shelf", name="Kho Nhà Sợi"),
        products=products,
        stock=stock,
        batches={"lot1": Workshop(sku="cotton-white-L", quantity=10), "lot2": Workshop(sku="shorts-navy-M", quantity=12)},
        slots=[Courier(area="province", pickup=date(2027, 1, 2), arrival=date(2027, 1, 2), source="Bưu cục Quận 7")],
        shipping={"city": 30000, "province": 45000},
        today=date(2026, 12, 28),
        notes={"area_city": "city means Ho Chi Minh City, any district", "size_chart": "M 48-57 kg, L 58-67 kg, XL 68-77 kg", "fabric": "cotton set 95% cotton 5% spandex, polo cotton piqué, shorts cotton khaki"},
    )


@cache
def people():
    return json.loads((HERE / "sample.json").read_text(encoding="utf-8"))


@cache
def built():
    """Replay the opening messages through the reader checks and the engine, once per process."""
    w = Workspace(shop=shop())
    prepared = Prepared()
    texts, spans = {}, {}

    def call(role, system, payload, output):
        from ..intelligence.provider import clean

        raw = prepared.generate(system, json.dumps(clean(payload), ensure_ascii=False), output.model_json_schema())
        return output.model_validate_json(raw.text)

    def run(chat, **action):
        nonlocal w
        w = transition(w, Command(key="seed", expected=w.version, chat=chat, action=action))

    for p in people():
        k = p["id"]
        run(k, kind="open", customer={"id": k, "name": p["name"]})
        for i, m in enumerate(p["messages"]):
            texts[k, i] = m["tr"]
            if m["from"] == "signed_po":
                run(k, kind="signed_po", text=m["text"], terms={"single": True})
            elif m["from"] == "merchant":
                run(k, kind="sent", text=m["text"], answers=m.get("answers", []))
            else:
                run(k, kind="customer", text=m["text"])
                out, _ = read(call, w, k)
                if not out["valid"]:
                    raise RuntimeError(f"Sample message cannot be applied: {m['text']} {out}")
                spans[k, i] = [[x["start"], x["end"]] for x in out["spans"] if x["message"] == i]
                run(k, kind="interpret", reading=out["proposal"]["reading"])
        for m, given in zip(w.chats[k].messages, p["messages"]):
            m.at = datetime.fromisoformat(given["at"]).replace(tzinfo=LOCAL).astimezone(UTC)
    # Revisions keep their order, so opening history needs no event log of its own.
    return w, texts, spans


def workspace(now=None):
    """A private copy. This morning's messages move so the newest arrived two minutes ago."""
    w = built()[0].model_copy(deep=True)
    if now:
        today = [m for c in w.chats.values() for m in c.messages if m.at.astimezone(LOCAL).date() == w.shop.today]
        shift = now - timedelta(minutes=2) - max(m.at for m in today)
        for m in today:
            m.at += shift
    return w
