from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hasher
from app.db.models import (
    Order,
    OrderItem,
    Shipment,
    ShipmentEvent,
    ShipmentItem,
    Tenant,
    User,
)

if not settings.seed_password:
    raise SystemExit("Set SEED_PASSWORD in .env")

engine = create_engine(settings.database_url)

# Fixed base time for deterministic demo timestamps (keeps seed idempotent).
# Past date so refund-window checks are meaningful.
BASE_TIME = datetime(2025, 12, 20, 10, 0, tzinfo=timezone.utc)


def _ensure_tenant(session, slug, name, refund_window_days):
    tenant = session.scalar(select(Tenant).where(Tenant.slug == slug))
    if tenant is None:
        tenant = Tenant(
            name=name, slug=slug, refund_window_days=refund_window_days
        )
        session.add(tenant)
        session.flush()
    else:
        tenant.name = name
        tenant.refund_window_days = refund_window_days
    return tenant


def _ensure_users(session, tenant, roles, password_hash):
    users = {}
    for role in roles:
        email = f"{role}@{tenant.slug}.com"
        user = session.scalar(
            select(User).where(
                User.tenant_id == tenant.id, User.email == email
            )
        )
        if user is None:
            user = User(
                tenant_id=tenant.id,
                email=email,
                password_hash=password_hash,
                role=role,
            )
            session.add(user)
        else:
            user.password_hash = password_hash
        users[role] = user
    session.flush()
    return users


def _ensure_extra_customer(session, tenant, email, password_hash):
    user = session.scalar(
        select(User).where(
            User.tenant_id == tenant.id, User.email == email
        )
    )
    if user is None:
        user = User(
            tenant_id=tenant.id,
            email=email,
            password_hash=password_hash,
            role="customer",
        )
        session.add(user)
    else:
        user.password_hash = password_hash
    session.flush()
    return user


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
        )
        session.add(order)
    else:
        order.customer_id = customer.id
        order.status = spec["status"]
        order.amount = spec["amount"]
        order.delivered_at = spec.get("delivered_at")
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
                tenant_id=tenant.id,
                order_id=order.id,
                product_name=spec["product_name"],
                sku=spec["sku"],
                quantity=spec["quantity"],
                unit_price=spec["unit_price"],
                line_total=spec["line_total"],
                currency="USD",
            )
            session.add(item)
        else:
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
            tenant_id=tenant.id,
            order_id=order.id,
            carrier=spec["carrier"],
            tracking_number=spec["tracking_number"],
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
            session.add(
                ShipmentItem(
                    tenant_id=tenant.id,
                    order_id=order.id,
                    shipment_id=shipment.id,
                    order_item_id=order_item.id,
                    shipped_quantity=spec["shipped_quantity"],
                    delivered_quantity=spec.get("delivered_quantity", 0),
                )
            )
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
            session.add(
                ShipmentEvent(
                    tenant_id=tenant.id,
                    shipment_id=shipment.id,
                    event_type=spec["event_type"],
                    description=spec.get("description"),
                    location=spec.get("location"),
                    occurred_at=spec["occurred_at"],
                )
            )
        else:
            existing.description = spec.get("description")
            existing.location = spec.get("location")
    session.flush()


def seed_data():
    password_hash = hasher.hash(settings.seed_password)

    # AST-1002 delivered timestamp: preserve existing, else now() - 2 days.
    ast_1002_delivered_at = datetime.now(timezone.utc) - timedelta(days=2)

    with Session(engine) as session, session.begin():
        # 1. Ensure tenants
        asteron = _ensure_tenant(session, "asteron", "Asteron", 7)
        borealis = _ensure_tenant(session, "borealis", "Borealis", 14)

        # 2. Ensure users
        asteron_users = _ensure_users(
            session,
            asteron,
            ["customer", "support_agent", "admin"],
            password_hash,
        )
        borealis_users = _ensure_users(
            session,
            borealis,
            ["customer", "support_agent"],
            password_hash,
        )
        asteron_customer = asteron_users["customer"]
        borealis_customer = borealis_users["customer"]
        asteron_customer2 = _ensure_extra_customer(
            session, asteron, "customer2@asteron.com", password_hash
        )

        # Preserve AST-1002 delivered_at if order already exists.
        existing_ast_1002 = session.scalar(
            select(Order).where(
                Order.tenant_id == asteron.id,
                Order.order_number == "AST-1002",
            )
        )
        if existing_ast_1002 is not None and existing_ast_1002.delivered_at:
            ast_1002_delivered_at = existing_ast_1002.delivered_at

        # 3. Ensure orders
        ast_1001 = _ensure_order(
            session,
            asteron,
            asteron_customer,
            {
                "order_number": "AST-1001",
                "status": "shipped",
                "amount": Decimal("149.99"),
            },
        )
        ast_1002 = _ensure_order(
            session,
            asteron,
            asteron_customer,
            {
                "order_number": "AST-1002",
                "status": "delivered",
                "delivered_at": ast_1002_delivered_at,
                "amount": Decimal("99.99"),
            },
        )
        ast_1003 = _ensure_order(
            session,
            asteron,
            asteron_customer,
            {
                "order_number": "AST-1003",
                "status": "shipped",
                "amount": Decimal("274.97"),
            },
        )
        ast_1004 = _ensure_order(
            session,
            asteron,
            asteron_customer,
            {
                "order_number": "AST-1004",
                "status": "partially_delivered",
                "amount": Decimal("59.98"),
            },
        )
        ast_1005 = _ensure_order(
            session,
            asteron,
            asteron_customer2,
            {
                "order_number": "AST-1005",
                "status": "delivered",
                "delivered_at": BASE_TIME + timedelta(days=1),
                "amount": Decimal("79.99"),
            },
        )
        bor_2001 = _ensure_order(
            session,
            borealis,
            borealis_customer,
            {
                "order_number": "BOR-2001",
                "status": "delivered",
                "delivered_at": BASE_TIME + timedelta(days=1),
                "amount": Decimal("89.99"),
            },
        )

        # 4. Ensure order items
        ast_1001_items = _ensure_order_items(
            session,
            asteron,
            ast_1001,
            [
                {
                    "product_name": "Widget A",
                    "sku": "WID-A",
                    "quantity": 2,
                    "unit_price": Decimal("49.99"),
                    "line_total": Decimal("99.98"),
                },
                {
                    "product_name": "Gadget B",
                    "sku": "GAD-B",
                    "quantity": 1,
                    "unit_price": Decimal("50.01"),
                    "line_total": Decimal("50.01"),
                },
            ],
        )
        ast_1002_items = _ensure_order_items(
            session,
            asteron,
            ast_1002,
            [
                {
                    "product_name": "Widget A",
                    "sku": "WID-A",
                    "quantity": 1,
                    "unit_price": Decimal("99.99"),
                    "line_total": Decimal("99.99"),
                },
            ],
        )
        ast_1003_items = _ensure_order_items(
            session,
            asteron,
            ast_1003,
            [
                {
                    "product_name": "Widget A",
                    "sku": "WID-A",
                    "quantity": 3,
                    "unit_price": Decimal("49.99"),
                    "line_total": Decimal("149.97"),
                },
                {
                    "product_name": "Gadget B",
                    "sku": "GAD-B",
                    "quantity": 2,
                    "unit_price": Decimal("62.50"),
                    "line_total": Decimal("125.00"),
                },
            ],
        )
        ast_1004_items = _ensure_order_items(
            session,
            asteron,
            ast_1004,
            [
                {
                    "product_name": "Widget A",
                    "sku": "WID-A",
                    "quantity": 2,
                    "unit_price": Decimal("29.99"),
                    "line_total": Decimal("59.98"),
                },
            ],
        )
        ast_1005_items = _ensure_order_items(
            session,
            asteron,
            ast_1005,
            [
                {
                    "product_name": "Widget A",
                    "sku": "WID-A",
                    "quantity": 1,
                    "unit_price": Decimal("79.99"),
                    "line_total": Decimal("79.99"),
                },
            ],
        )
        bor_2001_items = _ensure_order_items(
            session,
            borealis,
            bor_2001,
            [
                {
                    "product_name": "Widget A",
                    "sku": "WID-A",
                    "quantity": 1,
                    "unit_price": Decimal("89.99"),
                    "line_total": Decimal("89.99"),
                },
            ],
        )

        # 5. Ensure shipments
        ast_1001_ship = _ensure_shipment(
            session,
            asteron,
            ast_1001,
            {
                "carrier": "UPS",
                "tracking_number": "1ZAST1001",
                "status": "in_transit",
                "shipped_at": BASE_TIME,
                "estimated_delivery_at": BASE_TIME + timedelta(days=3),
            },
        )
        ast_1002_ship = _ensure_shipment(
            session,
            asteron,
            ast_1002,
            {
                "carrier": "FedEx",
                "tracking_number": "FDXAST1002",
                "status": "delivered",
                "shipped_at": ast_1002_delivered_at - timedelta(days=2),
                "estimated_delivery_at": ast_1002_delivered_at,
                "delivered_at": ast_1002_delivered_at,
            },
        )
        ast_1003_ship1 = _ensure_shipment(
            session,
            asteron,
            ast_1003,
            {
                "carrier": "UPS",
                "tracking_number": "1ZAST1003A",
                "status": "in_transit",
                "shipped_at": BASE_TIME,
                "estimated_delivery_at": BASE_TIME + timedelta(days=3),
            },
        )
        ast_1003_ship2 = _ensure_shipment(
            session,
            asteron,
            ast_1003,
            {
                "carrier": "UPS",
                "tracking_number": "1ZAST1003B",
                "status": "pending",
                "estimated_delivery_at": BASE_TIME + timedelta(days=6),
            },
        )
        ast_1004_ship = _ensure_shipment(
            session,
            asteron,
            ast_1004,
            {
                "carrier": "USPS",
                "tracking_number": "USPSAST1004",
                "status": "in_transit",
                "shipped_at": BASE_TIME,
                "estimated_delivery_at": BASE_TIME + timedelta(days=2),
            },
        )
        ast_1005_ship = _ensure_shipment(
            session,
            asteron,
            ast_1005,
            {
                "carrier": "UPS",
                "tracking_number": "1ZAST1005",
                "status": "delivered",
                "shipped_at": BASE_TIME,
                "estimated_delivery_at": BASE_TIME + timedelta(days=1),
                "delivered_at": BASE_TIME + timedelta(days=1),
            },
        )
        bor_2001_ship = _ensure_shipment(
            session,
            borealis,
            bor_2001,
            {
                "carrier": "DHL",
                "tracking_number": "DHLBOR2001",
                "status": "delivered",
                "shipped_at": BASE_TIME,
                "estimated_delivery_at": BASE_TIME + timedelta(days=2),
                "delivered_at": BASE_TIME + timedelta(days=1),
            },
        )

        # 6. Ensure shipment items
        _ensure_shipment_items(
            session,
            asteron,
            ast_1001_ship,
            ast_1001,
            [
                {"sku": "WID-A", "shipped_quantity": 2},
                {"sku": "GAD-B", "shipped_quantity": 1},
            ],
            ast_1001_items,
        )
        _ensure_shipment_items(
            session,
            asteron,
            ast_1002_ship,
            ast_1002,
            [
                {"sku": "WID-A", "shipped_quantity": 1, "delivered_quantity": 1},
            ],
            ast_1002_items,
        )
        _ensure_shipment_items(
            session,
            asteron,
            ast_1003_ship1,
            ast_1003,
            [
                {"sku": "WID-A", "shipped_quantity": 3},
                {"sku": "GAD-B", "shipped_quantity": 1},
            ],
            ast_1003_items,
        )
        _ensure_shipment_items(
            session,
            asteron,
            ast_1003_ship2,
            ast_1003,
            [
                {"sku": "GAD-B", "shipped_quantity": 1},
            ],
            ast_1003_items,
        )
        # Partial delivery: shipped 2, delivered 1, shipment still in_transit.
        _ensure_shipment_items(
            session,
            asteron,
            ast_1004_ship,
            ast_1004,
            [
                {"sku": "WID-A", "shipped_quantity": 2, "delivered_quantity": 1},
            ],
            ast_1004_items,
        )
        _ensure_shipment_items(
            session,
            asteron,
            ast_1005_ship,
            ast_1005,
            [
                {"sku": "WID-A", "shipped_quantity": 1, "delivered_quantity": 1},
            ],
            ast_1005_items,
        )
        _ensure_shipment_items(
            session,
            borealis,
            bor_2001_ship,
            bor_2001,
            [
                {"sku": "WID-A", "shipped_quantity": 1, "delivered_quantity": 1},
            ],
            bor_2001_items,
        )

        # 7. Ensure shipment events
        _ensure_shipment_events(
            session,
            asteron,
            ast_1001_ship,
            [
                {
                    "event_type": "picked_up",
                    "description": "Package picked up by carrier",
                    "location": "Asteron Warehouse, NJ",
                    "occurred_at": BASE_TIME,
                },
                {
                    "event_type": "in_transit",
                    "description": "Package in transit",
                    "location": "Columbus, OH",
                    "occurred_at": BASE_TIME + timedelta(hours=8),
                },
            ],
        )
        _ensure_shipment_events(
            session,
            asteron,
            ast_1002_ship,
            [
                {
                    "event_type": "picked_up",
                    "description": "Package picked up by carrier",
                    "location": "Asteron Warehouse, NJ",
                    "occurred_at": ast_1002_delivered_at - timedelta(days=2),
                },
                {
                    "event_type": "in_transit",
                    "description": "Package in transit",
                    "location": "Columbus, OH",
                    "occurred_at": ast_1002_delivered_at - timedelta(days=1),
                },
                {
                    "event_type": "delivered",
                    "description": "Package delivered",
                    "location": "Customer address",
                    "occurred_at": ast_1002_delivered_at,
                },
            ],
        )
        _ensure_shipment_events(
            session,
            asteron,
            ast_1003_ship1,
            [
                {
                    "event_type": "picked_up",
                    "description": "Package picked up by carrier",
                    "location": "Asteron Warehouse, NJ",
                    "occurred_at": BASE_TIME,
                },
                {
                    "event_type": "in_transit",
                    "description": "Package in transit",
                    "location": "Columbus, OH",
                    "occurred_at": BASE_TIME + timedelta(hours=8),
                },
            ],
        )
        _ensure_shipment_events(
            session,
            asteron,
            ast_1003_ship2,
            [
                {
                    "event_type": "pending",
                    "description": "Shipment awaiting dispatch",
                    "location": "Asteron Warehouse, NJ",
                    "occurred_at": BASE_TIME + timedelta(days=1),
                },
            ],
        )
        _ensure_shipment_events(
            session,
            asteron,
            ast_1004_ship,
            [
                {
                    "event_type": "picked_up",
                    "description": "Package picked up by carrier",
                    "location": "Asteron Warehouse, NJ",
                    "occurred_at": BASE_TIME,
                },
                {
                    "event_type": "in_transit",
                    "description": "Package in transit",
                    "location": "Columbus, OH",
                    "occurred_at": BASE_TIME + timedelta(hours=8),
                },
                {
                    "event_type": "partial_delivery",
                    "description": "Partial delivery - 1 of 2 items delivered",
                    "location": "Customer address",
                    "occurred_at": BASE_TIME + timedelta(days=1),
                },
            ],
        )
        _ensure_shipment_events(
            session,
            asteron,
            ast_1005_ship,
            [
                {
                    "event_type": "picked_up",
                    "description": "Package picked up by carrier",
                    "location": "Asteron Warehouse, NJ",
                    "occurred_at": BASE_TIME,
                },
                {
                    "event_type": "delivered",
                    "description": "Package delivered",
                    "location": "Customer address",
                    "occurred_at": BASE_TIME + timedelta(days=1),
                },
            ],
        )
        # Borealis: delayed then delivered; exception is a historical event.
        _ensure_shipment_events(
            session,
            borealis,
            bor_2001_ship,
            [
                {
                    "event_type": "picked_up",
                    "description": "Package picked up by carrier",
                    "location": "Borealis Warehouse, TX",
                    "occurred_at": BASE_TIME,
                },
                {
                    "event_type": "exception",
                    "description": "Delivery delayed due to weather",
                    "location": "Dallas, TX",
                    "occurred_at": BASE_TIME + timedelta(hours=12),
                },
                {
                    "event_type": "delivered",
                    "description": "Package delivered after delay",
                    "location": "Customer address",
                    "occurred_at": BASE_TIME + timedelta(days=1),
                },
            ],
        )

    print("Seed completed successfully.")


try:
    seed_data()
finally:
    engine.dispose()
