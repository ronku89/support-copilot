"""Seed demo data for AI Support Copilot.

Usage:
    python -m app.db.seed --profile small --seed 42 --ref-date 2026-01-01

Profiles:
    small  (default) -- fast CI/test dataset, Asteron tenant only
    large            -- full Asteron enterprise dataset (not yet implemented)
"""
import argparse
import random
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hasher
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
    Tenant,
    User,
)


# ---------------------------------------------------------------------------
# helpers (idempotent _ensure_* pattern)
# ---------------------------------------------------------------------------

def _ensure_tenant(session, slug, name, refund_window_days, refund_agent_limit):
    tenant = session.scalar(select(Tenant).where(Tenant.slug == slug))
    if tenant is None:
        tenant = Tenant(
            name=name, slug=slug,
            refund_window_days=refund_window_days,
            refund_agent_limit=refund_agent_limit,
        )
        session.add(tenant)
    else:
        tenant.name = name
        tenant.refund_window_days = refund_window_days
        tenant.refund_agent_limit = refund_agent_limit
    session.flush()
    return tenant


def _ensure_user(session, tenant, email, role, password_hash):
    user = session.scalar(
        select(User).where(User.tenant_id == tenant.id, User.email == email)
    )
    if user is None:
        user = User(
            tenant_id=tenant.id, email=email,
            password_hash=password_hash, role=role,
        )
        session.add(user)
    else:
        user.password_hash = password_hash
        user.role = role
    session.flush()
    return user


def _ensure_category(session, tenant, name, slug, parent):
    cat = session.scalar(
        select(Category).where(Category.tenant_id == tenant.id, Category.slug == slug)
    )
    if cat is None:
        cat = Category(
            tenant_id=tenant.id, name=name, slug=slug,
            parent_id=parent.id if parent else None,
        )
        session.add(cat)
    else:
        cat.name = name
        cat.parent_id = parent.id if parent else None
    session.flush()
    return cat


def _ensure_brand(session, tenant, name, slug):
    brand = session.scalar(
        select(Brand).where(Brand.tenant_id == tenant.id, Brand.slug == slug)
    )
    if brand is None:
        brand = Brand(tenant_id=tenant.id, name=name, slug=slug)
        session.add(brand)
    else:
        brand.name = name
    session.flush()
    return brand


def _ensure_location(session, tenant, name, kind, city, state):
    loc = session.scalar(
        select(Location).where(Location.tenant_id == tenant.id, Location.name == name)
    )
    if loc is None:
        loc = Location(
            tenant_id=tenant.id, name=name, kind=kind,
            city=city, state=state, country="US",
        )
        session.add(loc)
    else:
        loc.kind = kind
        loc.city = city
        loc.state = state
    session.flush()
    return loc


def _ensure_product(session, tenant, sku, name, brand, category, price, description=None):
    prod = session.scalar(
        select(Product).where(Product.tenant_id == tenant.id, Product.sku == sku)
    )
    if prod is None:
        prod = Product(
            tenant_id=tenant.id, sku=sku, name=name,
            brand_id=brand.id if brand else None,
            category_id=category.id,
            description=description,
            unit_price=price, currency="USD", is_active=True,
        )
        session.add(prod)
    else:
        prod.name = name
        prod.brand_id = brand.id if brand else None
        prod.category_id = category.id
        prod.unit_price = price
    session.flush()
    return prod


def _ensure_inventory(session, tenant, product, location, qty):
    inv = session.scalar(
        select(Inventory).where(
            Inventory.tenant_id == tenant.id,
            Inventory.product_id == product.id,
            Inventory.location_id == location.id,
        )
    )
    if inv is None:
        session.add(Inventory(
            tenant_id=tenant.id, product_id=product.id,
            location_id=location.id, quantity=qty,
        ))
    else:
        inv.quantity = qty
    session.flush()


def _ensure_order(session, tenant, customer, spec):
    order = session.scalar(
        select(Order).where(
            Order.tenant_id == tenant.id,
            Order.order_number == spec["order_number"],
        )
    )
    if order is None:
        order = Order(
            tenant_id=tenant.id,
            customer_id=customer.id,
            order_number=spec["order_number"],
            status=spec["status"],
            delivered_at=spec.get("delivered_at"),
            amount=spec["amount"],
            channel=spec.get("channel", "online"),
            location_id=spec.get("location_id"),
        )
        session.add(order)
    else:
        order.customer_id = customer.id
        order.status = spec["status"]
        order.amount = spec["amount"]
        order.delivered_at = spec.get("delivered_at")
        order.channel = spec.get("channel", "online")
        order.location_id = spec.get("location_id")
    session.flush()
    return order


def _ensure_order_items(session, tenant, order, item_specs):
    items = {}
    for spec in item_specs:
        item = session.scalar(
            select(OrderItem).where(
                OrderItem.tenant_id == tenant.id,
                OrderItem.order_id == order.id,
                OrderItem.sku == spec["sku"],
            )
        )
        if item is None:
            item = OrderItem(
                tenant_id=tenant.id, order_id=order.id,
                product_id=spec.get("product_id"),
                product_name=spec["product_name"], sku=spec["sku"],
                quantity=spec["quantity"], unit_price=spec["unit_price"],
                line_total=spec["line_total"], currency="USD",
            )
            session.add(item)
        else:
            item.product_id = spec.get("product_id")
            item.product_name = spec["product_name"]
            item.quantity = spec["quantity"]
            item.unit_price = spec["unit_price"]
            item.line_total = spec["line_total"]
        session.flush()
        items[spec["sku"]] = item
    return items


def _ensure_shipment(session, tenant, order, spec):
    shipment = session.scalar(
        select(Shipment).where(
            Shipment.tenant_id == tenant.id,
            Shipment.tracking_number == spec["tracking_number"],
        )
    )
    if shipment is None:
        shipment = Shipment(
            tenant_id=tenant.id, order_id=order.id,
            carrier=spec["carrier"], tracking_number=spec["tracking_number"],
            status=spec["status"],
            shipped_at=spec.get("shipped_at"),
            estimated_delivery_at=spec.get("estimated_delivery_at"),
            delivered_at=spec.get("delivered_at"),
        )
        session.add(shipment)
    else:
        shipment.order_id = order.id
        shipment.carrier = spec["carrier"]
        shipment.status = spec["status"]
        shipment.shipped_at = spec.get("shipped_at")
        shipment.estimated_delivery_at = spec.get("estimated_delivery_at")
        shipment.delivered_at = spec.get("delivered_at")
    session.flush()
    return shipment


def _ensure_shipment_items(session, tenant, shipment, order, item_specs, order_items):
    for spec in item_specs:
        order_item = order_items[spec["sku"]]
        existing = session.scalar(
            select(ShipmentItem).where(
                ShipmentItem.tenant_id == tenant.id,
                ShipmentItem.shipment_id == shipment.id,
                ShipmentItem.order_item_id == order_item.id,
            )
        )
        if existing is None:
            session.add(ShipmentItem(
                tenant_id=tenant.id, order_id=order.id,
                shipment_id=shipment.id, order_item_id=order_item.id,
                shipped_quantity=spec["shipped_quantity"],
                delivered_quantity=spec.get("delivered_quantity", 0),
            ))
        else:
            existing.shipped_quantity = spec["shipped_quantity"]
            existing.delivered_quantity = spec.get("delivered_quantity", 0)
    session.flush()


def _ensure_shipment_events(session, tenant, shipment, event_specs):
    for spec in event_specs:
        existing = session.scalar(
            select(ShipmentEvent).where(
                ShipmentEvent.tenant_id == tenant.id,
                ShipmentEvent.shipment_id == shipment.id,
                ShipmentEvent.event_type == spec["event_type"],
                ShipmentEvent.occurred_at == spec["occurred_at"],
            )
        )
        if existing is None:
            session.add(ShipmentEvent(
                tenant_id=tenant.id, shipment_id=shipment.id,
                event_type=spec["event_type"],
                description=spec.get("description"),
                location=spec.get("location"),
                occurred_at=spec["occurred_at"],
            ))
        else:
            existing.description = spec.get("description")
            existing.location = spec.get("location")
    session.flush()


def _ensure_payment(session, tenant, order, method, status, processed_at):
    existing = session.scalar(
        select(Payment).where(
            Payment.tenant_id == tenant.id,
            Payment.order_id == order.id,
            Payment.method == method,
        )
    )
    if existing is None:
        session.add(Payment(
            tenant_id=tenant.id, order_id=order.id,
            method=method, amount=order.amount, currency="USD",
            status=status, processed_at=processed_at,
        ))
    else:
        existing.status = status
        existing.processed_at = processed_at
        existing.amount = order.amount
    session.flush()


def _ensure_refund(session, tenant, order, requested_by, reason, amount, status):
    existing = session.scalar(
        select(RefundRequest).where(
            RefundRequest.tenant_id == tenant.id,
            RefundRequest.order_id == order.id,
            RefundRequest.status.in_(("pending", "approved")),
        )
    )
    if existing is not None:
        return existing
    refund = RefundRequest(
        tenant_id=tenant.id, order_id=order.id,
        requested_by=requested_by.id, amount=amount,
        reason=reason, status=status,
    )
    session.add(refund)
    session.flush()
    return refund


def _ensure_case(session, tenant, customer, order, subject, description, status, priority):
    existing = session.scalar(
        select(SupportCase).where(
            SupportCase.tenant_id == tenant.id,
            SupportCase.customer_id == customer.id,
            SupportCase.subject == subject,
        )
    )
    if existing is not None:
        return existing
    case = SupportCase(
        tenant_id=tenant.id, case_number=f"CASE-{session.query(SupportCase).count() + 1000}",
        customer_id=customer.id,
        order_id=order.id if order else None,
        subject=subject, description=description,
        status=status, priority=priority,
    )
    session.add(case)
    session.flush()
    return case


def _ensure_case_message(session, tenant, case, sender, body, is_internal=False):
    existing = session.scalar(
        select(CaseMessage).where(
            CaseMessage.tenant_id == tenant.id,
            CaseMessage.case_id == case.id,
            CaseMessage.sender_id == sender.id,
            CaseMessage.body == body,
        )
    )
    if existing is not None:
        return existing
    msg = CaseMessage(
        tenant_id=tenant.id, case_id=case.id,
        sender_id=sender.id, sender_role=sender.role,
        body=body, is_internal=is_internal,
    )
    session.add(msg)
    session.flush()
    return msg


def _ensure_audit_log(session, tenant, user, action, details):
    existing = session.scalar(
        select(AuditLog).where(
            AuditLog.tenant_id == tenant.id,
            AuditLog.user_id == user.id if user else None,
            AuditLog.action == action,
        )
    )
    if existing is not None:
        return existing
    log = AuditLog(
        tenant_id=tenant.id, user_id=user.id if user else None,
        action=action, details=details,
    )
    session.add(log)
    session.flush()
    return log


# ---------------------------------------------------------------------------
# small profile
# ---------------------------------------------------------------------------

SMALL_CATEGORIES = [
    ("Electronics", "electronics", [
        ("Headphones", "headphones"), ("Laptops", "laptops"),
        ("Smartphones", "smartphones"), ("TVs", "tvs"),
    ]),
    ("Apparel", "apparel", [
        ("Menswear", "menswear"), ("Womenswear", "womenswear"),
    ]),
    ("Grocery", "grocery", [
        ("Snacks", "snacks"), ("Beverages", "beverages"),
    ]),
    ("Home & Kitchen", "home-kitchen", [
        ("Cookware", "cookware"), ("Bedding", "bedding"),
    ]),
    ("Toys", "toys", [
        ("Board Games", "board-games"), ("Plush Toys", "plush-toys"),
    ]),
    ("Office Supplies", "office-supplies", [
        ("Paper", "paper"), ("Writing", "writing"),
    ]),
    ("Sports", "sports", [
        ("Fitness", "fitness"), ("Outdoor", "outdoor"),
    ]),
    ("Beauty", "beauty", [
        ("Skincare", "skincare"), ("Haircare", "haircare"),
    ]),
]

SMALL_BRANDS = [
    ("Samsung", "samsung"), ("Apple", "apple"), ("Sony", "sony"),
    ("Bose", "bose"), ("LG", "lg"),
    ("Nike", "nike"), ("Adidas", "adidas"), ("Levis", "levis"),
    ("Kraft", "kraft"), ("Pepsi", "pepsi"),
    ("IKEA", "ikea"), ("Philips", "philips"),
    ("Hasbro", "hasbro"), ("Mattel", "mattel"),
    ("Faber-Castell", "faber-castell"),
]


def seed_small(session, ref_date: datetime, rng: random.Random, password_hash: str):
    """Small Asteron dataset -- CI/tests friendly."""
    ref = ref_date

    # --- tenant + users
    tenant = _ensure_tenant(session, "asteron", "Asteron", 7, Decimal("500.00"))

    users = {}
    for i in range(1, 6):
        users[f"customer{i}"] = _ensure_user(
            session, tenant, f"customer{i}@asteron.com", "customer", password_hash
        )
    for i in range(1, 4):
        users[f"agent{i}"] = _ensure_user(
            session, tenant, f"agent{i}@asteron.com", "support_agent", password_hash
        )
    users["lead"] = _ensure_user(
        session, tenant, "lead@asteron.com", "support_lead", password_hash
    )
    users["admin"] = _ensure_user(
        session, tenant, "admin@asteron.com", "admin", password_hash
    )

    # --- categories (8 top + 16 sub)
    cats = {}
    for top_name, top_slug, subs in SMALL_CATEGORIES:
        top = _ensure_category(session, tenant, top_name, top_slug, None)
        cats[top_slug] = top
        for sub_name, sub_slug in subs:
            sub = _ensure_category(session, tenant, sub_name, sub_slug, top)
            cats[sub_slug] = sub

    # --- brands
    brands = {}
    for b_name, b_slug in SMALL_BRANDS:
        brands[b_slug] = _ensure_brand(session, tenant, b_name, b_slug)

    # --- locations (2 warehouses + 1 store)
    wh1 = _ensure_location(session, tenant, "Newark NJ Warehouse", "warehouse", "Newark", "NJ")
    wh2 = _ensure_location(session, tenant, "Dallas TX Warehouse", "warehouse", "Dallas", "TX")
    store1 = _ensure_location(session, tenant, "Asteron Store Manhattan", "store", "New York", "NY")

    # --- products (40) spread across sub-categories
    product_specs = [
        ("Samsung 55in 4K TV", "tvs", "samsung", 499.99),
        ("Samsung Galaxy S24", "smartphones", "samsung", 899.99),
        ("Apple AirPods Pro", "headphones", "apple", 249.99),
        ("Apple MacBook Air M3", "laptops", "apple", 1099.99),
        ("Sony WH-1000XM5", "headphones", "sony", 349.99),
        ("Sony Bravia 65in TV", "tvs", "sony", 1299.99),
        ("Bose QuietComfort Ultra", "headphones", "bose", 429.99),
        ("LG OLED 55in", "tvs", "lg", 1499.99),
        ("LG Gram 14 Laptop", "laptops", "lg", 999.99),
        ("Nike Air Max 270", "menswear", "nike", 129.99),
        ("Nike Dri-FIT Hoodie", "menswear", "nike", 69.99),
        ("Adidas Ultraboost", "womenswear", "adidas", 139.99),
        ("Adidas Classic Tee", "menswear", "adidas", 29.99),
        ("Levis 501 Jeans", "menswear", "levis", 89.99),
        ("Levis Trucker Jacket", "womenswear", "levis", 119.99),
        ("Kraft Mac & Cheese 12pk", "snacks", "kraft", 15.99),
        ("Kraft BBQ Sauce", "snacks", "kraft", 7.99),
        ("Pepsi 24-pack Cans", "beverages", "pepsi", 12.99),
        ("Pepsi Zero Sugar 12pk", "beverages", "pepsi", 9.99),
        ("IKEA KALLAX Shelf", "cookware", "ikea", 79.99),
        ("IKEA MALM Bed Frame", "bedding", "ikea", 199.99),
        ("IKEA POÄNG Chair", "cookware", "ikea", 149.99),
        ("Philips Air Fryer", "cookware", "philips", 129.99),
        ("Philips Hue Smart Bulb", "cookware", "philips", 49.99),
        ("Hasbro Monopoly", "board-games", "hasbro", 24.99),
        ("Hasbro Nerf Blaster", "plush-toys", "hasbro", 34.99),
        ("Mattel Hot Wheels 10pk", "plush-toys", "mattel", 19.99),
        ("Mattel Barbie Doll", "plush-toys", "mattel", 29.99),
        ("Faber-Castell Pencils 12pk", "writing", "faber-castell", 6.99),
        ("Faber-Castell Sketch Set", "writing", "faber-castell", 14.99),
        ("Samsung 1TB SSD", "laptops", "samsung", 99.99),
        ("Sony Wireless Earbuds", "headphones", "sony", 149.99),
        ("Apple Watch Series 9", "smartphones", "apple", 399.99),
        ("Bose SoundLink Flex", "headphones", "bose", 149.99),
        ("LG 27in Monitor", "laptops", "lg", 199.99),
        ("Nike Running Shorts", "menswear", "nike", 39.99),
        ("Adidas Track Pants", "menswear", "adidas", 59.99),
        ("Kraft Chocolate Chips", "snacks", "kraft", 5.99),
        ("IKEA Duvet Cover", "bedding", "ikea", 39.99),
        ("Philips LED Floor Lamp", "cookware", "philips", 89.99),
    ]
    products = {}
    for idx, (name, cat_slug, brand_slug, price) in enumerate(product_specs, start=1):
        sku = f"AST-SKU-{idx:04d}"
        prod = _ensure_product(
            session, tenant, sku, name,
            brands.get(brand_slug), cats[cat_slug], Decimal(str(price)),
            description=f"{name} - from {brand_slug}",
        )
        products[sku] = prod

    # --- inventory (~120 rows: 40 products x 3 locations)
    for idx, prod in enumerate(products.values(), start=1):
        _ensure_inventory(session, tenant, prod, wh1, 100 + idx)
        _ensure_inventory(session, tenant, prod, wh2, 50 + idx)
        _ensure_inventory(session, tenant, prod, store1, 10 + (idx % 20))

    # --- orders (30) -- deterministic mix
    customer_keys = ["customer1", "customer2", "customer3", "customer4", "customer5"]
    product_list = list(products.values())
    orders = []

    # 30 orders: 25 online + 5 store
    for idx in range(1, 31):
        cust = users[customer_keys[idx % 5]]
        channel = "store" if idx > 25 else "online"
        location = store1 if channel == "store" else None

        # status distribution
        if idx <= 10:
            status = "delivered"
            days_ago = 2 + (idx % 5)  # within refund window
            delivered_at = ref - timedelta(days=days_ago)
        elif idx <= 15:
            status = "shipped"
            delivered_at = None
        elif idx <= 20:
            status = "in_transit"
            delivered_at = None
        elif idx <= 25:
            status = "delivered"
            days_ago = 10 + (idx % 5)  # past refund window
            delivered_at = ref - timedelta(days=days_ago)
        else:
            status = "delivered"
            delivered_at = ref - timedelta(days=1)

        # pick 2-3 products per order
        n_items = 2 + (idx % 2)
        chosen = [product_list[(idx * 3 + j) % len(product_list)] for j in range(n_items)]
        total = sum((p.unit_price * (1 + (idx + j) % 3)) for j, p in enumerate(chosen))
        order_num = f"AST-{1000 + idx}"
        order = _ensure_order(session, tenant, cust, {
            "order_number": order_num,
            "status": status,
            "delivered_at": delivered_at,
            "amount": total,
            "channel": channel,
            "location_id": location.id if location else None,
        })
        item_specs = []
        for j, p in enumerate(chosen):
            qty = 1 + (idx + j) % 3
            item_specs.append({
                "product_id": p.id,
                "product_name": p.name,
                "sku": p.sku,
                "quantity": qty,
                "unit_price": p.unit_price,
                "line_total": p.unit_price * qty,
            })
        order_items = _ensure_order_items(session, tenant, order, item_specs)
        orders.append((order, order_items, channel))

        # payment
        method = rng.choice(["card", "paypal", "net30"] if channel == "online" else ["card", "store_credit"])
        _ensure_payment(session, tenant, order, method, "succeeded", delivered_at or ref)

        # shipments -- only online orders
        if channel == "online":
            tracking = f"AST-TRK-{1000 + idx}"
            ship_status = status if status in ("shipped", "in_transit", "delivered") else "pending"
            ship = _ensure_shipment(session, tenant, order, {
                "carrier": rng.choice(["UPS", "FedEx", "USPS"]),
                "tracking_number": tracking,
                "status": ship_status,
                "shipped_at": (delivered_at - timedelta(days=2)) if delivered_at else (ref - timedelta(days=1)),
                "estimated_delivery_at": (delivered_at + timedelta(days=1)) if delivered_at else (ref + timedelta(days=3)),
                "delivered_at": delivered_at,
            })
            _ensure_shipment_items(
                session, tenant, ship, order,
                [{"sku": sku, "shipped_quantity": it.quantity, "delivered_quantity": it.quantity if status == "delivered" else 0}
                 for sku, it in order_items.items()],
                order_items,
            )
            event_specs = [
                {"event_type": "picked_up", "description": "Package picked up",
                 "location": f"{ship.carrier} facility",
                 "occurred_at": (delivered_at - timedelta(days=2)) if delivered_at else (ref - timedelta(days=1))},
            ]
            if status in ("in_transit", "delivered"):
                event_specs.append({
                    "event_type": "in_transit", "description": "In transit",
                    "location": "Regional hub",
                    "occurred_at": (delivered_at - timedelta(days=1)) if delivered_at else ref,
                })
            if status == "delivered" and delivered_at:
                event_specs.append({
                    "event_type": "delivered", "description": "Delivered",
                    "location": "Customer address",
                    "occurred_at": delivered_at,
                })
            _ensure_shipment_events(session, tenant, ship, event_specs)

    # --- refunds (5) + edge cases
    # Edge case 1: day-7 delivered (eligible, exactly at boundary)
    cust1 = users["customer1"]
    day7_order = _ensure_order(session, tenant, cust1, {
        "order_number": "AST-EDGE-DAY7",
        "status": "delivered",
        "delivered_at": ref - timedelta(days=7),
        "amount": Decimal("89.99"),
        "channel": "online",
    })
    _ensure_order_items(session, tenant, day7_order, [{
        "product_id": product_list[0].id,
        "product_name": product_list[0].name,
        "sku": product_list[0].sku,
        "quantity": 1,
        "unit_price": Decimal("89.99"),
        "line_total": Decimal("89.99"),
    }])

    # Edge case 2: day-8 delivered (expired)
    day8_order = _ensure_order(session, tenant, cust1, {
        "order_number": "AST-EDGE-DAY8",
        "status": "delivered",
        "delivered_at": ref - timedelta(days=8),
        "amount": Decimal("89.99"),
        "channel": "online",
    })
    _ensure_order_items(session, tenant, day8_order, [{
        "product_id": product_list[1].id,
        "product_name": product_list[1].name,
        "sku": product_list[1].sku,
        "quantity": 1,
        "unit_price": Decimal("89.99"),
        "line_total": Decimal("89.99"),
    }])

    # Edge case 3: over-limit refund ($1500 > agent limit $500)
    overlimit_order = _ensure_order(session, tenant, users["customer2"], {
        "order_number": "AST-EDGE-OVERLIMIT",
        "status": "delivered",
        "delivered_at": ref - timedelta(days=2),
        "amount": Decimal("1500.00"),
        "channel": "online",
    })
    _ensure_order_items(session, tenant, overlimit_order, [{
        "product_id": product_list[4].id,
        "product_name": product_list[4].name,
        "sku": product_list[4].sku,
        "quantity": 2,
        "unit_price": Decimal("750.00"),
        "line_total": Decimal("1500.00"),
    }])
    _ensure_refund(
        session, tenant, overlimit_order, users["customer2"],
        "Damaged", Decimal("1500.00"), "pending",
    )

    # Edge case 4: normal under-limit pending refund
    _ensure_refund(
        session, tenant, orders[0][0], users[customer_keys[1]],
        "Wrong item", orders[0][0].amount, "pending",
    )

    # Edge case 5: cross-customer refund (customer2 on customer1's order) -- made by customer2
    cross_order = orders[1][0]
    _ensure_refund(
        session, tenant, cross_order, users["customer2"],
        "Damaged", cross_order.amount, "pending",
    )

    # --- cases (5) + case messages (20)
    case_specs = [
        ("AST-1001 damaged in transit", "Box arrived crushed", orders[0][0], "open", "high"),
        ("Missing item in AST-1002", "Only 1 of 2 items arrived", orders[1][0], "in_progress", "normal"),
        ("Refund question for AST-1003", "When will refund process?", orders[2][0], "open", "normal"),
        ("Late delivery AST-1004", "Delivered 3 days late", orders[3][0], "resolved", "low"),
        ("Store pickup issue AST-1026", "Store could not find order", orders[25][0], "closed", "normal"),
    ]
    for subject, desc, order, status, priority in case_specs:
        case = _ensure_case(session, tenant, users["customer1"], order, subject, desc, status, priority)
        _ensure_case_message(session, tenant, case, users["customer1"], "Opened this case, please help.")
        _ensure_case_message(session, tenant, case, users["agent1"], "Thanks, reviewing now.")
        _ensure_case_message(session, tenant, case, users["agent1"], "Internal note: check warehouse footage.", is_internal=True)
        _ensure_case_message(session, tenant, case, users["customer1"], "Any update?")

    # --- audit logs (20)
    for i in range(20):
        _ensure_audit_log(session, tenant, users["admin"], f"seed.audit.{i+1}", {"index": i + 1})


# ---------------------------------------------------------------------------
# entry point
# ---------------------------------------------------------------------------

def seed_data(profile: str = "small", seed: int = 42, ref_date: str | None = None):
    if not settings.seed_password:
        raise SystemExit("Set SEED_PASSWORD in .env")

    if settings.app_env == "production":
        raise SystemExit(
            "Refusing to seed in production. Set APP_ENV=development or pass --force."
        )

    password_hash = hasher.hash(settings.seed_password)
    rng = random.Random(seed)

    if ref_date:
        ref = datetime.fromisoformat(ref_date).replace(tzinfo=timezone.utc)
    else:
        # default: seeding day (for large demo) -- small default 2026-01-01 for deterministic
        ref = datetime(2026, 1, 1, 10, 0, tzinfo=timezone.utc) if profile == "small" else datetime.now(timezone.utc)

    engine = create_engine(settings.database_url)
    try:
        with Session(engine) as session, session.begin():
            if profile == "small":
                seed_small(session, ref, rng, password_hash)
            elif profile == "large":
                raise SystemExit("large profile not yet implemented")
            else:
                raise SystemExit(f"unknown profile: {profile}")
        print(f"Seed complete ({profile}).")
    finally:
        engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed Asteron demo data")
    parser.add_argument("--profile", choices=["small", "large"], default="small")
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--ref-date", default=None, help="ISO date, e.g. 2026-01-01")
    parser.add_argument("--force", action="store_true", help="Allow seeding in production")
    args = parser.parse_args()

    if settings.app_env == "production" and not args.force:
        raise SystemExit("Refusing to seed in production. Pass --force to override.")
    seed_data(profile=args.profile, seed=args.seed, ref_date=args.ref_date)
