"""Large Asteron enterprise dataset -- deterministic bulk seed."""
import uuid
from datetime import timedelta
from decimal import Decimal

from sqlalchemy import func, select

from app.db.models import (
    AuditLog,
    Brand,
    CaseMessage,
    Category,
    Inventory,
    Location,
    Order,
    OrderItem,
    Payment,
    Product,
    RefundRequest,
    Shipment,
    ShipmentEvent,
    ShipmentItem,
    SupportCase,
    User,
)
from app.db.seed import common as c
from app.db.seed import generators as g
from app.db.seed import us_data as us

NAMESPACE = uuid.UUID("6f1c2a9e-3b7d-4c8a-9e2f-1a2b3c4d5e6f")
BATCH = 500

# Base counts (scale=1.0)
BASE = {
    "customers": 10000,
    "wholesale_pct": 15,
    "agents": 45,
    "leads": 10,
    "admins": 5,
    "products": 5000,
    "locations": 126,
    "inventory": 100000,
    "orders": 50000,
    "order_items": 125000,
    "shipments": 40000,
    "shipment_events": 180000,
    "payments": 52000,
    "refunds": 4000,
    "cases": 6000,
    "case_messages": 25000,
    "audit_logs": 20000,
}

CATEGORY_TREE = [
    ("Electronics", "electronics", ["headphones", "laptops", "smartphones", "tvs"]),
    ("Apparel", "apparel", ["menswear", "womenswear"]),
    ("Grocery", "grocery", ["snacks", "beverages"]),
    ("Home & Kitchen", "home-kitchen", ["cookware", "bedding"]),
    ("Toys", "toys", ["board-games", "plush-toys"]),
    ("Office Supplies", "office-supplies", ["paper", "writing"]),
    ("Sports", "sports", ["fitness", "outdoor"]),
    ("Beauty", "beauty", ["skincare", "haircare"]),
]


def _id(seed: int, key: str) -> uuid.UUID:
    return uuid.uuid5(NAMESPACE, f"{seed}:asteron:{key}")


def _n(base: int, scale: float) -> int:
    return max(1, int(base * scale))


def _batch(session, objs):
    session.add_all(objs)
    session.flush()


def seed_large(session, ref_date, rng, password_hash, scale: float = 1.0, seed: int = 42):
    if not (0 < scale <= 1.0):
        raise SystemExit("scale must be in (0, 1.0]")

    ref = ref_date
    tenant = c.ensure_tenant(session, "asteron", "Asteron", 7, Decimal("500.00"))

    n_cust = _n(BASE["customers"], scale)
    n_ws = max(1, int(n_cust * BASE["wholesale_pct"] / 100))
    n_agents = _n(BASE["agents"], scale)
    n_leads = _n(BASE["leads"], scale)
    n_admins = _n(BASE["admins"], scale)
    n_products = _n(BASE["products"], scale)
    n_locations = max(2, _n(BASE["locations"], scale))
    n_inventory = _n(BASE["inventory"], scale)
    n_orders = _n(BASE["orders"], scale)
    n_items = _n(BASE["order_items"], scale)
    n_shipments = _n(BASE["shipments"], scale)
    n_events = _n(BASE["shipment_events"], scale)
    n_payments = _n(BASE["payments"], scale)
    n_refunds = _n(BASE["refunds"], scale)
    n_cases = _n(BASE["cases"], scale)
    n_case_msgs = _n(BASE["case_messages"], scale)
    n_audit = _n(BASE["audit_logs"], scale)

    # ---- users (deterministic uuid5)
    customers = []
    for i in range(n_cust):
        ctype = "wholesale" if i < n_ws else "retail"
        customers.append(User(
            id=_id(seed, f"customer:{i}"),
            tenant_id=tenant.id,
            email=f"customer{i}@example.com",
            password_hash=password_hash,
            role="customer",
            customer_type=ctype,
        ))
    for i in range(n_agents):
        customers.append(User(
            id=_id(seed, f"agent:{i}"), tenant_id=tenant.id,
            email=f"agent{i}@asteron.example.com",
            password_hash=password_hash, role="support_agent",
        ))
    for i in range(n_leads):
        customers.append(User(
            id=_id(seed, f"lead:{i}"), tenant_id=tenant.id,
            email=f"lead{i}@asteron.example.com",
            password_hash=password_hash, role="support_lead",
        ))
    for i in range(n_admins):
        customers.append(User(
            id=_id(seed, f"admin:{i}"), tenant_id=tenant.id,
            email=f"admin{i}@asteron.example.com",
            password_hash=password_hash, role="admin",
        ))
    _batch(session, customers)

    customer_ids = [u.id for u in customers if u.role == "customer"]
    admin_ids = [u.id for u in customers if u.role == "admin"]

    # ---- categories (8 top + 16 sub)
    cat_ids = {}
    cats = []
    for top_name, top_slug, subs in CATEGORY_TREE:
        top_id = _id(seed, f"cat:{top_slug}")
        cats.append(Category(id=top_id, tenant_id=tenant.id, name=top_name, slug=top_slug))
        cat_ids[top_slug] = top_id
        for sub_slug in subs:
            sub_id = _id(seed, f"cat:{sub_slug}")
            cats.append(Category(id=sub_id, tenant_id=tenant.id, name=sub_slug.title(),
                                 slug=sub_slug, parent_id=top_id))
            cat_ids[sub_slug] = sub_id
    _batch(session, cats)

    # ---- brands (from generators)
    brand_ids = {}
    brands = []
    all_brand_names = sorted({b for names in g.BRANDS_BY_CATEGORY.values() for b in names})
    for b in all_brand_names:
        slug = b.lower().replace(" ", "-").replace("&", "and").replace(".", "").replace("'", "")
        bid = _id(seed, f"brand:{slug}")
        brands.append(Brand(id=bid, tenant_id=tenant.id, name=b, slug=slug))
        brand_ids[b] = bid
    _batch(session, brands)

    # ---- locations (warehouses + stores across US states)
    loc_ids = []
    locations = []
    states = list(us.US_STATES.keys())
    for i in range(n_locations):
        if i < len(us.WAREHOUSE_REGIONS):
            region, st, city = us.WAREHOUSE_REGIONS[i]
            name, kind = f"{city} {st} Warehouse", "warehouse"
        else:
            st = states[i % len(states)]
            city = us.US_STATES[st]["cities"][i % len(us.US_STATES[st]["cities"])]
            name, kind = f"Asteron Store {city} {st}", "store"
        lid = _id(seed, f"loc:{i}")
        locations.append(Location(id=lid, tenant_id=tenant.id, name=name, kind=kind,
                                  city=city, state=st, country="US"))
        loc_ids.append(lid)
    _batch(session, locations)
    warehouse_ids = [loc.id for loc in locations if loc.kind == "warehouse"]
    store_ids = [loc.id for loc in locations if loc.kind == "store"]
    if not store_ids:
        store_ids = warehouse_ids

    # ---- products
    sub_cats = [(top_name, top_slug, subs) for top_name, top_slug, subs in CATEGORY_TREE]
    brand_for_cat = {}
    for top_name, top_slug, _ in sub_cats:
        brand_for_cat[top_slug] = g.BRANDS_BY_CATEGORY.get(top_slug, all_brand_names)

    products = []
    product_ids = []
    product_price = {}
    for i in range(n_products):
        top_name, top_slug, subs = sub_cats[i % len(sub_cats)]
        sub = subs[i % len(subs)]
        bnames = g.BRANDS_BY_CATEGORY.get(top_slug, all_brand_names)
        brand = bnames[i % len(bnames)]
        pname = g.product_name_for(rng, sub, brand)
        price = Decimal(str(g.price_for(rng, sub)))
        pid = _id(seed, f"product:{i}")
        sku = f"AST-L-{i:06d}"
        products.append(Product(
            id=pid, tenant_id=tenant.id, sku=sku, name=pname,
            brand_id=brand_ids[brand], category_id=cat_ids[sub],
            description=f"{pname} - {brand}",
            unit_price=price, currency="USD", is_active=True,
        ))
        product_ids.append(pid)
        product_price[pid] = price
    for i in range(0, len(products), BATCH):
        _batch(session, products[i:i + BATCH])

    # ---- inventory (unique product x location pairs, warehouses + stores)
    capacity = len(product_ids) * len(loc_ids)
    if n_inventory > capacity:
        n_inventory = capacity
    inventory = []
    n_products = len(product_ids)
    warehouse_id_set = set(warehouse_ids)
    for i in range(n_inventory):
        pid = product_ids[i % n_products]
        lid = loc_ids[(i // n_products) % len(loc_ids)]
        if lid in warehouse_id_set:
            qty = 50 + rng.randint(0, 450)
        else:
            qty = 5 + rng.randint(0, 75)
        inventory.append(Inventory(
            id=_id(seed, f"inv:{i}"), tenant_id=tenant.id,
            product_id=pid, location_id=lid, quantity=qty,
        ))
    for i in range(0, len(inventory), BATCH):
        _batch(session, inventory[i:i + BATCH])

    # ---- orders over 18 months, holiday seasonality
    orders = []
    order_ids = []
    order_total = {}
    for i in range(n_orders):
        oid = _id(seed, f"order:{i}")
        cust = customers[i % len(customer_ids)]
        order_num = f"AST-L-{i:07d}"
        dt = g.order_datetime(rng, ref, months_back_max=18)
        delivered_at = dt + timedelta(days=rng.randint(2, 7))
        if delivered_at > ref:
            status = rng.choice(["shipped", "in_transit", "pending"])
            delivered_at = None
        else:
            status = "delivered"
        amount = Decimal("0")
        o = Order(
            id=oid, tenant_id=tenant.id, customer_id=cust.id,
            order_number=order_num, status=status,
            delivered_at=delivered_at, amount=amount,
            channel="online" if i % 5 else "store",
            location_id=store_ids[i % len(store_ids)] if i % 5 == 0 else None,
            created_at=dt,
        )
        orders.append(o)
        order_ids.append(oid)
    for i in range(0, len(orders), BATCH):
        _batch(session, orders[i:i + BATCH])

    # ---- order items (sum to order amount)
    items = []
    for i in range(n_items):
        oid = order_ids[i % len(order_ids)]
        pid = product_ids[i % len(product_ids)]
        qty = 1 + (i % 3)
        price = product_price[pid]
        line = price * qty
        order_total[oid] = order_total.get(oid, Decimal("0")) + line
        items.append(OrderItem(
            id=_id(seed, f"item:{i}"), tenant_id=tenant.id,
            order_id=oid, product_id=pid,
            product_name=products[i % len(products)].name,
            sku=products[i % len(products)].sku,
            quantity=qty, unit_price=price, line_total=line, currency="USD",
        ))
    for i in range(0, len(items), BATCH):
        _batch(session, items[i:i + BATCH])

    # update order amounts
    for oid, total in order_total.items():
        session.query(Order).filter(Order.id == oid).update({"amount": total})
    session.flush()

    # ---- shipments (for online orders) + items + events
    online_orders = [o for o in orders if o.channel == "online"]
    shipments = []
    shipment_ids = []
    for i in range(min(n_shipments, len(online_orders))):
        o = online_orders[i]
        sid = _id(seed, f"ship:{i}")
        carrier = us.CARRIERS[i % len(us.CARRIERS)]
        shipments.append(Shipment(
            id=sid, tenant_id=tenant.id, order_id=o.id,
            carrier=carrier, tracking_number=f"AST-L-TRK-{i:07d}",
            status="delivered" if o.delivered_at else "in_transit",
            shipped_at=(o.created_at + timedelta(days=1)) if o.created_at else None,
            estimated_delivery_at=(o.created_at + timedelta(days=5)) if o.created_at else None,
            delivered_at=o.delivered_at,
        ))
        shipment_ids.append(sid)
    for i in range(0, len(shipments), BATCH):
        _batch(session, shipments[i:i + BATCH])

    # shipment items (one per shipment for simplicity)
    ship_items = []
    for i, sid in enumerate(shipment_ids):
        oid = online_orders[i].id
        oi = session.scalar(select(OrderItem).where(OrderItem.order_id == oid).limit(1))
        if oi is None:
            continue
        ship_items.append(ShipmentItem(
            id=_id(seed, f"shipitem:{i}"), tenant_id=tenant.id,
            order_id=oid, shipment_id=sid, order_item_id=oi.id,
            shipped_quantity=oi.quantity,
            delivered_quantity=oi.quantity if online_orders[i].delivered_at else 0,
        ))
    for i in range(0, len(ship_items), BATCH):
        _batch(session, ship_items[i:i + BATCH])

    # shipment events
    events = []
    event_types = ["picked_up", "in_transit", "out_for_delivery", "delivered"]
    for i in range(n_events):
        sid = shipment_ids[i % len(shipment_ids)]
        etype = event_types[i % len(event_types)]
        occurred = ref - timedelta(days=rng.randint(0, 540))
        events.append(ShipmentEvent(
            id=_id(seed, f"event:{i}"), tenant_id=tenant.id,
            shipment_id=sid, event_type=etype,
            description=f"{etype} event", location="Carrier facility",
            occurred_at=occurred,
        ))
    for i in range(0, len(events), BATCH):
        _batch(session, events[i:i + BATCH])

    # ---- payments
    payments = []
    for i in range(n_payments):
        oid = order_ids[i % len(order_ids)]
        o = orders[i % len(orders)]
        payments.append(Payment(
            id=_id(seed, f"payment:{i}"), tenant_id=tenant.id,
            order_id=oid, method=rng.choice(["card", "paypal", "net30"]),
            amount=order_total.get(oid, Decimal("0")), currency="USD",
            status="succeeded", processed_at=o.created_at or ref,
        ))
    for i in range(0, len(payments), BATCH):
        _batch(session, payments[i:i + BATCH])

    # ---- refunds (delivered orders only)
    delivered = [o for o in orders if o.status == "delivered"]
    refunds = []
    for i in range(min(n_refunds, len(delivered))):
        o = delivered[i]
        refunds.append(RefundRequest(
            id=_id(seed, f"refund:{i}"), tenant_id=tenant.id,
            order_id=o.id, requested_by=o.customer_id,
            amount=order_total.get(o.id, Decimal("0")),
            reason=rng.choice(["Damaged", "Wrong item", "Changed mind"]),
            status=rng.choice(["pending", "approved", "rejected"]),
        ))
    for i in range(0, len(refunds), BATCH):
        _batch(session, refunds[i:i + BATCH])

    # ---- cases + messages
    cases = []
    case_ids = []
    for i in range(n_cases):
        cid = _id(seed, f"case:{i}")
        cust = customers[i % len(customer_ids)]
        o = orders[i % len(orders)]
        cases.append(SupportCase(
            id=cid, tenant_id=tenant.id, case_number=f"CASE-L-{i:06d}",
            customer_id=cust.id, order_id=o.id,
            subject=f"Support case {i}", description="Seeded support case",
            status=rng.choice(["open", "in_progress", "resolved", "closed"]),
            priority=rng.choice(["low", "normal", "high"]),
        ))
        case_ids.append(cid)
    for i in range(0, len(cases), BATCH):
        _batch(session, cases[i:i + BATCH])

    case_msgs = []
    for i in range(n_case_msgs):
        cid = case_ids[i % len(case_ids)]
        sender = customers[i % len(customer_ids)]
        is_internal = i % 4 == 0
        case_msgs.append(CaseMessage(
            id=_id(seed, f"casemsg:{i}"), tenant_id=tenant.id,
            case_id=cid, sender_id=sender.id, sender_role=sender.role,
            body=f"Seeded message {i}", is_internal=is_internal,
        ))
    for i in range(0, len(case_msgs), BATCH):
        _batch(session, case_msgs[i:i + BATCH])

    # ---- audit logs
    audits = []
    for i in range(n_audit):
        admin_id = admin_ids[i % len(admin_ids)]
        audits.append(AuditLog(
            id=_id(seed, f"audit:{i}"), tenant_id=tenant.id,
            user_id=admin_id, action=f"seed.large.{i}",
            details={"index": i},
        ))
    for i in range(0, len(audits), BATCH):
        _batch(session, audits[i:i + BATCH])

    return tenant.id


def consistency_report(session, tenant_id) -> dict:
    """Return a report dict with counts and consistency checks."""
    counts = {}
    for model, name in [
        (User, "users"), (Category, "categories"), (Brand, "brands"),
        (Location, "locations"), (Product, "products"), (Inventory, "inventory"),
        (Order, "orders"), (OrderItem, "order_items"), (Shipment, "shipments"),
        (ShipmentItem, "shipment_items"), (ShipmentEvent, "shipment_events"),
        (Payment, "payments"), (RefundRequest, "refund_requests"),
        (SupportCase, "support_cases"), (CaseMessage, "case_messages"),
        (AuditLog, "audit_logs"),
    ]:
        counts[name] = session.scalar(
            select(func.count()).select_from(model).where(model.tenant_id == tenant_id)
        )

    # consistency checks
    checks = {}
    order_total = session.scalar(
        select(func.coalesce(func.sum(Order.amount), 0)).where(Order.tenant_id == tenant_id)
    )
    item_total = session.scalar(
        select(func.coalesce(func.sum(OrderItem.line_total), 0))
        .where(OrderItem.tenant_id == tenant_id)
    )
    checks["order_total_vs_items"] = (Decimal(order_total) == Decimal(item_total),
                                      str(order_total), str(item_total))

    refunds = counts["refund_requests"]
    checks["refunds_le_orders"] = refunds <= counts["orders"]
    checks["shipments_le_orders"] = counts["shipments"] <= counts["orders"]

    # inventory: no duplicate (product_id, location_id)
    dup = session.scalar(
        select(func.count()).select_from(
            select(Inventory.product_id, Inventory.location_id)
            .where(Inventory.tenant_id == tenant_id)
            .group_by(Inventory.product_id, Inventory.location_id)
            .having(func.count() > 1)
            .subquery()
        )
    )
    checks["inventory_no_duplicate_pairs"] = (dup == 0, dup)

    # inventory: all reference valid products and locations in tenant
    orphan_p = session.scalar(
        select(func.count()).select_from(Inventory)
        .where(Inventory.tenant_id == tenant_id)
        .where(~Inventory.product_id.in_(
            select(Product.id).where(Product.tenant_id == tenant_id)))
    )
    orphan_l = session.scalar(
        select(func.count()).select_from(Inventory)
        .where(Inventory.tenant_id == tenant_id)
        .where(~Inventory.location_id.in_(
            select(Location.id).where(Location.tenant_id == tenant_id)))
    )
    checks["inventory_valid_refs"] = (orphan_p == 0 and orphan_l == 0, orphan_p, orphan_l)

    return {"counts": counts, "checks": checks}
