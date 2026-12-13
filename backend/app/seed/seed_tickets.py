"""Load fictional ShopNova purchases and support conversations without resetting progress."""

from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..database import get_engine, init_db
from ..models import Customer, Order, Ticket, TicketMessage
from .common import load_records, shopnova_id

CUSTOMERS = {
    "Ayesha": "pro",
    "Bruno": "free",
    "Cleo": "enterprise",
    "Dara": "free",
    "Elio": "pro",
    "Farah": "free",
    "Gita": "enterprise",
    "Hugo": "free",
    "Iris": "pro",
    "Jules": "free",
    "Kian": "enterprise",
    "Lina": "pro",
    "Mira": "free",
    "Noel": "pro",
    "Omar": "free",
    "Priya": "enterprise",
    "Quinn": "free",
    "Rafi": "pro",
    "Sora": "free",
    "Tariq": "enterprise",
}

# Order number, customer, item, USD, fulfillment status.
ORDERS = [
    ("ORD-1234", "Ayesha", "NovaBuds", "89.99", "shipped"),
    ("ORD-1235", "Bruno", "USB-C cable", "14.99", "delivered"),
    ("ORD-1236", "Cleo", "NovaDock Pro", "159.00", "processing"),
    ("ORD-1237", "Dara", "NovaMouse", "25.00", "shipped"),
    ("ORD-1238", "Elio", "NovaSound Mini", "49.95", "delivered"),
    ("ORD-1239", "Farah", "Keyboard cover", "12.50", "refunded"),
    ("ORD-1240", "Gita", "Monitor stand", "59.00", "shipped"),
    ("ORD-1241", "Hugo", "Laptop sleeve", "29.99", "processing"),
    ("ORD-1242", "Iris", "Desk microphone", "79.00", "delivered"),
    ("ORD-1243", "Jules", "Webcam", "45.00", "shipped"),
    ("ORD-1244", "Kian", "USB-C hub", "42.50", "delivered"),
    ("ORD-1245", "Lina", "NovaBuds", "89.99", "delivered"),
    ("ORD-1246", "Mira", "Tablet case", "24.00", "processing"),
    ("ORD-1247", "Noel", "Wireless charger", "34.50", "shipped"),
    ("ORD-1248", "Omar", "Desk lamp", "32.00", "delivered"),
    ("ORD-1249", "Priya", "Conference camera", "219.00", "processing"),
    ("ORD-1250", "Quinn", "Mouse pad", "10.00", "delivered"),
    ("ORD-1251", "Rafi", "Keyboard", "69.00", "delivered"),
    ("ORD-1252", "Sora", "Headphone stand", "19.00", "shipped"),
    ("ORD-1253", "Tariq", "HDMI adapter", "26.00", "delivered"),
    ("ORD-1254", "Bruno", "Noise cancelling headphones", "149.99", "delivered"),
    ("ORD-1255", "Cleo", "Studio monitor", "329.00", "delivered"),
    ("ORD-1256", "Dara", "Laptop stand", "38.00", "refunded"),
    ("ORD-1257", "Elio", "Travel adapter", "18.95", "refunded"),
    ("ORD-1258", "Farah", "Tablet", "279.00", "delivered"),
    ("ORD-1259", "Gita", "Wireless presenter", "39.00", "shipped"),
    ("ORD-1260", "Hugo", "NovaSound Mini", "49.95", "processing"),
    ("ORD-1261", "Iris", "USB microphone", "64.00", "refunded"),
    ("ORD-1262", "Jules", "Phone case", "16.50", "delivered"),
    ("ORD-1263", "Kian", "Ethernet adapter", "22.00", "processing"),
]


def seed_tickets(db: Session) -> None:
    tenant_id = shopnova_id(db)
    customers = {}
    for name, plan in CUSTOMERS.items():
        email = f"{name.lower()}@shopnova.example"
        customer = db.scalar(select(Customer).filter_by(tenant_id=tenant_id, email=email))
        if customer is None:
            customer = Customer(tenant_id=tenant_id, name=name, email=email, plan=plan)
            db.add(customer)
        customers[name] = customer
    db.flush()

    for number, name, item, price, status in ORDERS:
        owner = customers[name].id
        order = db.scalar(select(Order).filter_by(order_number=number))
        if order is not None:
            if order.customer_id != owner:
                raise ValueError(f"{number} already belongs to another customer")
            continue
        db.add(
            Order(
                customer_id=owner,
                order_number=number,
                status=status,
                total=Decimal(price),
                items_json=[{"name": item, "quantity": 1, "unit_price": price}],
            )
        )

    for sample in load_records("sample_tickets.json"):
        identity = {
            "tenant_id": tenant_id,
            "customer_id": customers[sample["customer"]].id,
            "subject": sample["subject"],
        }
        if db.scalar(select(Ticket.id).filter_by(**identity)) is not None:
            continue
        ticket = Ticket(**identity, body=sample["body"], channel=sample["channel"])
        db.add(ticket)
        db.flush()
        db.add(TicketMessage(ticket_id=ticket.id, author_type="customer", body=ticket.body))


def main() -> None:
    init_db()
    with Session(get_engine()) as db, db.begin():
        seed_tickets(db)
    print("ShopNova customers, orders, tickets and opening messages are ready.")


if __name__ == "__main__":
    main()
