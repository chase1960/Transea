"""Read/seed only BayHack master data using the installed frePPLe Django ORM."""
import json
import os
from datetime import datetime, timedelta

from django.db import transaction
from freppledb.input.models import (
    Buffer, Customer, Demand, Item, ItemSupplier, Location, Operation,
    OperationDependency, OperationMaterial, OperationPlan, PurchaseOrder, Supplier,
)

PREFIX = "BAYHACK:"
SOURCE = "bayhack-rescue"
AS_OF = datetime(2026, 12, 18)
OPS = [("OP-02", "Leg processing", 2, []),
       ("OP-01", "Surface processing", 2, []),
       ("OP-03", "Assembly", 1, ["OP-01", "OP-02"]),
       ("OP-04", "Packing and handover", 1, ["OP-03"])]


def name(value):
    return PREFIX + value


def date(value):
    return value.date().isoformat()


@transaction.atomic
def seed():
    location, _ = Location.objects.get_or_create(name=name("FACTORY"), defaults={"source": SOURCE})
    customer, _ = Customer.objects.get_or_create(name=name("EXPORT"), defaults={"source": SOURCE})
    wood, _ = Item.objects.get_or_create(name=name("WOOD-01"), defaults={"source": SOURCE})
    finished, _ = Item.objects.get_or_create(name=name("TABLE"), defaults={"source": SOURCE})
    Buffer.objects.get_or_create(item=wood, location=location, defaults={"onhand": 30, "source": SOURCE})
    operations = {}
    for code, description, duration, dependencies in OPS:
        output = finished if code == "OP-04" else Item.objects.get_or_create(name=name(code + "-OUTPUT"), defaults={"source": SOURCE})[0]
        operation, _ = Operation.objects.get_or_create(name=name(code), defaults={"description": description, "type": "fixed_time", "location": location, "item": output, "duration": timedelta(days=duration), "source": SOURCE})
        operations[code] = operation
        OperationMaterial.objects.get_or_create(operation=operation, item=output, type="end", defaults={"quantity": 1, "source": SOURCE})
        if code == "OP-01":
            OperationMaterial.objects.get_or_create(operation=operation, item=wood, type="start", defaults={"quantity": -1, "source": SOURCE})
        for dependency in dependencies:
            previous = operations[dependency]
            OperationDependency.objects.get_or_create(operation=operation, blockedby=previous, defaults={"quantity": 1, "source": SOURCE})
            OperationMaterial.objects.get_or_create(operation=operation, item=previous.item, type="start", defaults={"quantity": -1, "source": SOURCE})

    for i, day in enumerate([27, 28, 29], 1):
        Demand.objects.get_or_create(name=name(f"O-00{i}"), defaults={"customer": customer, "item": finished, "location": location, "due": datetime(2026, 12, day), "quantity": 40, "minshipment": 40, "priority": 1 if i == 1 else 2, "status": "open", "source": SOURCE})

    suppliers = {}
    for code, lead, cost, maximum in [("S0", 1, 100, 90), ("A", 2, 115, 50), ("B", 3, 120, 90)]:
        supplier, _ = Supplier.objects.get_or_create(name=name(code), defaults={"source": SOURCE})
        suppliers[code] = supplier
        ItemSupplier.objects.get_or_create(item=wood, location=location, supplier=supplier, defaults={"leadtime": timedelta(days=lead), "cost": cost, "sizeminimum": 10, "sizemaximum": maximum, "source": SOURCE})
    OperationPlan.objects.get_or_create(reference=name("PO-001"), defaults={"type": "PO", "status": "confirmed", "quantity": 90, "startdate": AS_OF, "enddate": datetime(2026, 12, 19), "item": wood, "location": location, "supplier": suppliers["S0"], "source": SOURCE})


def read():
    rows = Demand.objects.filter(source=SOURCE, status="open").order_by("name")
    orders = [{"id": r.name.removeprefix(PREFIX), "qty": int(r.quantity), "due": date(r.due), "priority": max(1, 4-r.priority)} for r in rows]
    if not orders:
        raise RuntimeError("BayHack master data is missing")
    operations = []
    for code, _, _, _ in OPS:
        op = Operation.objects.get(name=name(code), source=SOURCE)
        deps = list(OperationDependency.objects.filter(operation=op).values_list("blockedby_id", flat=True))
        operations.append({"id": code, "duration": op.duration.total_seconds() / 86400, "deps": [d.removeprefix(PREFIX) for d in deps], "material": OperationMaterial.objects.filter(operation=op, item_id=name("WOOD-01"), quantity__lt=0).exists()})
    quotes = {}
    for q in ItemSupplier.objects.filter(source=SOURCE).order_by("supplier_id"):
        supplier = q.supplier_id.removeprefix(PREFIX)
        quotes[supplier] = {"cap": int(q.sizemaximum), "price": float(q.cost), "moq": int(q.sizeminimum), "date": date(AS_OF+q.leadtime)}
    po = PurchaseOrder.objects.get(reference=name("PO-001"), source=SOURCE)
    stock = Buffer.objects.get(item_id=name("WOOD-01"), location_id=name("FACTORY"), source=SOURCE)
    return {"source": "frepple-django-postgresql", "orders": orders, "operations": operations, "quotes": quotes, "purchase": {"id": "PO-001", "qty": int(po.quantity), "date": date(po.enddate)}, "stock": int(stock.onhand)}


if os.environ.get("RESCUE_NATIVE_ACTION") == "seed":
    seed()

print("RESCUE_RESULT=" + json.dumps(read(), separators=(",", ":")))
