from datetime import date
from .models import (
    Shop,
    Merchant,
    Warehouse,
    Stock,
    Variant,
    Workshop,
    Product,
    Price,
    Workspace,
    Conversation,
    Customer,
    Message,
)
from datetime import datetime, timezone


def demo():
    products = {}
    stock = {}
    for code, name, retail, bulk in [
        ("cotton", "Bộ thun cotton", 120000, 105000),
        ("linen", "Bộ lanh", 190000, 160000),
        ("sport", "Bộ thể thao", 150000, 130000),
    ]:
        products[code] = Product(
            name=name,
            unit="bộ",
            price=Price(retail=retail, wholesale=bulk, threshold=10),
        )
        for color in ("black", "white", "blue", "red"):
            for size in ("S", "M", "L", "XL"):
                sku = f"{code}-{color}-{size}"
                stock[sku] = Stock(
                    warehouse="shop",
                    variant=Variant(product=code, color=color, size=size),
                    available=6 if sku == "cotton-white-L" else 20,
                )
    shop = Shop(
        merchant=Merchant(
            id="demo",
            name="Mây",
            exchange="Đổi hàng chưa sử dụng trong 7 ngày, cần hóa đơn",
        ),
        warehouse=Warehouse(id="shop", name="Kho Mây"),
        products=products,
        stock=stock,
        batches={"lot1": Workshop(sku="cotton-white-L", quantity=10)},
        slots=[],
        shipping={"city": 30000, "province": 45000},
        today=date(2026, 12, 28),
    )
    w = Workspace(shop=shop)
    for i, (name, text) in enumerate(
        [
            ("Mai", "Shop còn màu đỏ không?"),
            ("Hạnh", "Chị muốn đổi size"),
            ("Vy", "Phí giao hàng bao nhiêu?"),
        ]
    ):
        w.chats[str(i)] = Conversation(
            customer=Customer(id=str(i), name=name),
            messages=[
                Message(
                    author="customer",
                    text=text,
                    at=datetime(2026, 12, 28, tzinfo=timezone.utc),
                )
            ],
            pending=[0],
        )
    return w
