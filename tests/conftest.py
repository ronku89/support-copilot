from datetime import datetime, timedelta, timezone
from decimal import Decimal
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.redis import client
from app.core.security import hasher
from app.db.models import (
    AuditLog,
    Brand,
    CaseMessage,
    Customer,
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


@pytest.fixture(autouse=True)
def clean_redis():
    for pattern in ("rl:*", "answer:*"):
        for key in client.scan_iter(pattern):
            client.delete(key)


def _cleanup_tenant_rows(conn, tenant_ids):
    params = {"t1": tenant_ids[0], "t2": tenant_ids[1]}
    conn.execute(delete(CaseMessage).where(CaseMessage.tenant_id.in_(tenant_ids)))
    conn.execute(delete(Payment).where(Payment.tenant_id.in_(tenant_ids)))
    conn.execute(delete(Inventory).where(Inventory.tenant_id.in_(tenant_ids)))
    conn.execute(delete(Product).where(Product.tenant_id.in_(tenant_ids)))
    conn.execute(delete(Category).where(Category.tenant_id.in_(tenant_ids)))
    conn.execute(delete(Brand).where(Brand.tenant_id.in_(tenant_ids)))
    conn.execute(delete(Location).where(Location.tenant_id.in_(tenant_ids)))
    conn.execute(delete(ShipmentEvent).where(ShipmentEvent.tenant_id.in_(tenant_ids)))
    conn.execute(delete(ShipmentItem).where(ShipmentItem.tenant_id.in_(tenant_ids)))
    conn.execute(delete(SupportCase).where(SupportCase.tenant_id.in_(tenant_ids)))
    conn.execute(delete(Shipment).where(Shipment.tenant_id.in_(tenant_ids)))
    conn.execute(delete(OrderItem).where(OrderItem.tenant_id.in_(tenant_ids)))
    conn.execute(delete(AuditLog).where(AuditLog.tenant_id.in_(tenant_ids)))
    conn.execute(delete(RefundRequest).where(RefundRequest.tenant_id.in_(tenant_ids)))
    conn.execute(delete(Order).where(Order.tenant_id.in_(tenant_ids)))
    conn.execute(delete(User).where(User.tenant_id.in_(tenant_ids)))
    conn.execute(delete(Customer).where(Customer.tenant_id.in_(tenant_ids)))

    thread_ids = conn.execute(
        text("SELECT thread_id FROM checkpoint_thread_owners WHERE tenant_id IN (:t1, :t2)"),
        params,
    ).scalars().all()
    for thread_id in thread_ids:
        for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
            conn.execute(text(f"DELETE FROM {table} WHERE thread_id = :tid"), {"tid": thread_id})
    conn.execute(
        text("DELETE FROM checkpoint_thread_owners WHERE tenant_id IN (:t1, :t2)"),
        params,
    )
    conn.execute(delete(Tenant).where(Tenant.id.in_(tenant_ids)))


@pytest.fixture
def support_data():
    owner = create_engine(settings.database_url)
    tenant_id, other_tenant_id = uuid4(), uuid4()
    customer_id, other_customer_id = uuid4(), uuid4()
    customer_identity_id, other_customer_identity_id = uuid4(), uuid4()
    other_tenant_customer_id = uuid4()
    other_tenant_customer_identity_id = uuid4()
    order_ids = [uuid4() for _ in range(8)]
    (order_id, other_order_id, foreign_order_id, eligible_id,
     expired_id, missing_date_id, partial_ship_id, partial_delivery_id) = order_ids

    now = datetime.now(timezone.utc)

    with Session(owner, expire_on_commit=False) as s, s.begin():
        s.add_all([
            Tenant(id=tenant_id, name="Test", slug=tenant_id.hex, refund_window_days=7, refund_agent_limit=10000),
            Tenant(id=other_tenant_id, name="Other", slug=other_tenant_id.hex, refund_window_days=30, refund_agent_limit=10000),
        ])
        s.flush()
        s.add_all([
            Customer(id=customer_identity_id, tenant_id=tenant_id, customer_number=f"TEST-{customer_identity_id.hex}", customer_type="retail"),
            Customer(id=other_customer_identity_id, tenant_id=tenant_id, customer_number=f"TEST-{other_customer_identity_id.hex}", customer_type="retail"),
            Customer(id=other_tenant_customer_identity_id, tenant_id=other_tenant_id, customer_number=f"TEST-{other_tenant_customer_identity_id.hex}", customer_type="retail"),
        ])
        s.flush()
        s.add_all([
            User(id=customer_id, tenant_id=tenant_id, email=f"{customer_id}@test.com", password_hash="x", role="customer", customer_type="retail", customer_id=customer_identity_id),
            User(id=other_customer_id, tenant_id=tenant_id, email=f"{other_customer_id}@test.com", password_hash="x", role="customer", customer_type="retail", customer_id=other_customer_identity_id),
            User(id=other_tenant_customer_id, tenant_id=other_tenant_id, email=f"{other_tenant_customer_id}@test.com", password_hash="x", role="customer", customer_type="retail", customer_id=other_tenant_customer_identity_id),
        ])
        s.flush()
        s.add_all([
            Order(id=order_id, tenant_id=tenant_id, customer_id=customer_identity_id, order_number="TEST-1001", status="shipped", amount=1499),
            Order(id=other_order_id, tenant_id=tenant_id, customer_id=other_customer_identity_id, order_number="TEST-1002", status="delivered", amount=999, delivered_at=now - timedelta(days=2)),
            Order(id=foreign_order_id, tenant_id=other_tenant_id, customer_id=other_tenant_customer_identity_id, order_number="FOREIGN-1001", status="delivered", amount=500, delivered_at=now - timedelta(days=20)),
            Order(id=eligible_id, tenant_id=tenant_id, customer_id=customer_identity_id, order_number="TEST-1003", status="delivered", amount=1499, delivered_at=now - timedelta(days=2)),
            Order(id=expired_id, tenant_id=tenant_id, customer_id=customer_identity_id, order_number="TEST-1004", status="delivered", amount=1499, delivered_at=now - timedelta(days=10)),
            Order(id=missing_date_id, tenant_id=tenant_id, customer_id=customer_identity_id, order_number="TEST-1005", status="delivered", amount=1499, delivered_at=None),
            Order(id=partial_ship_id, tenant_id=tenant_id, customer_id=customer_identity_id, order_number="TEST-1006", status="shipped", amount=27997),
            Order(id=partial_delivery_id, tenant_id=tenant_id, customer_id=customer_identity_id, order_number="TEST-1007", status="partially_delivered", amount=5998),
        ])
        s.flush()

        base_items = [
            OrderItem(tenant_id=tenant_id, order_id=order_id, product_name="Widget A", sku="WID-A", quantity=2, unit_price=Decimal("49.99"), line_total=Decimal("99.98"), currency="USD"),
            OrderItem(tenant_id=tenant_id, order_id=order_id, product_name="Gadget B", sku="GAD-B", quantity=1, unit_price=Decimal("50.01"), line_total=Decimal("50.01"), currency="USD"),
            OrderItem(tenant_id=tenant_id, order_id=other_order_id, product_name="Widget A", sku="WID-A", quantity=1, unit_price=Decimal("999.00"), line_total=Decimal("999.00"), currency="USD"),
            OrderItem(tenant_id=other_tenant_id, order_id=foreign_order_id, product_name="Widget A", sku="WID-A", quantity=1, unit_price=Decimal("500.00"), line_total=Decimal("500.00"), currency="USD"),
            OrderItem(tenant_id=tenant_id, order_id=partial_ship_id, product_name="Widget A", sku="WID-A", quantity=3, unit_price=Decimal("49.99"), line_total=Decimal("149.97"), currency="USD"),
            OrderItem(tenant_id=tenant_id, order_id=partial_ship_id, product_name="Gadget B", sku="GAD-B", quantity=2, unit_price=Decimal("62.50"), line_total=Decimal("125.00"), currency="USD"),
            OrderItem(tenant_id=tenant_id, order_id=partial_delivery_id, product_name="Widget A", sku="WID-A", quantity=2, unit_price=Decimal("29.99"), line_total=Decimal("59.98"), currency="USD"),
        ]
        s.add_all(base_items)
        s.flush()
        item_by_order_sku = {(i.order_id, i.sku): i for i in base_items}

        ship_1001 = Shipment(id=uuid4(), tenant_id=tenant_id, order_id=order_id, carrier="UPS", tracking_number="TEST-TRK-1001", status="in_transit", shipped_at=now - timedelta(days=1), estimated_delivery_at=now + timedelta(days=2))
        ship_1002 = Shipment(id=uuid4(), tenant_id=tenant_id, order_id=other_order_id, carrier="FedEx", tracking_number="TEST-TRK-1002", status="delivered", shipped_at=now - timedelta(days=4), estimated_delivery_at=now - timedelta(days=2), delivered_at=now - timedelta(days=2))
        ship_foreign = Shipment(id=uuid4(), tenant_id=other_tenant_id, order_id=foreign_order_id, carrier="DHL", tracking_number="TEST-TRK-FOREIGN", status="delivered", shipped_at=now - timedelta(days=22), estimated_delivery_at=now - timedelta(days=20), delivered_at=now - timedelta(days=20))
        ship_1006_a = Shipment(id=uuid4(), tenant_id=tenant_id, order_id=partial_ship_id, carrier="UPS", tracking_number="TEST-TRK-1006A", status="in_transit", shipped_at=now - timedelta(days=1), estimated_delivery_at=now + timedelta(days=2))
        ship_1006_b = Shipment(id=uuid4(), tenant_id=tenant_id, order_id=partial_ship_id, carrier="UPS", tracking_number="TEST-TRK-1006B", status="pending", estimated_delivery_at=now + timedelta(days=5))
        ship_1007 = Shipment(id=uuid4(), tenant_id=tenant_id, order_id=partial_delivery_id, carrier="USPS", tracking_number="TEST-TRK-1007", status="in_transit", shipped_at=now - timedelta(days=1), estimated_delivery_at=now + timedelta(days=2))
        s.add_all([ship_1001, ship_1002, ship_foreign, ship_1006_a, ship_1006_b, ship_1007])
        s.flush()

        s.add_all([
            ShipmentItem(tenant_id=tenant_id, order_id=order_id, shipment_id=ship_1001.id, order_item_id=item_by_order_sku[(order_id, "WID-A")].id, shipped_quantity=2, delivered_quantity=0),
            ShipmentItem(tenant_id=tenant_id, order_id=order_id, shipment_id=ship_1001.id, order_item_id=item_by_order_sku[(order_id, "GAD-B")].id, shipped_quantity=1, delivered_quantity=0),
            ShipmentItem(tenant_id=tenant_id, order_id=other_order_id, shipment_id=ship_1002.id, order_item_id=item_by_order_sku[(other_order_id, "WID-A")].id, shipped_quantity=1, delivered_quantity=1),
            ShipmentItem(tenant_id=other_tenant_id, order_id=foreign_order_id, shipment_id=ship_foreign.id, order_item_id=item_by_order_sku[(foreign_order_id, "WID-A")].id, shipped_quantity=1, delivered_quantity=1),
            ShipmentItem(tenant_id=tenant_id, order_id=partial_ship_id, shipment_id=ship_1006_a.id, order_item_id=item_by_order_sku[(partial_ship_id, "WID-A")].id, shipped_quantity=3, delivered_quantity=0),
            ShipmentItem(tenant_id=tenant_id, order_id=partial_ship_id, shipment_id=ship_1006_a.id, order_item_id=item_by_order_sku[(partial_ship_id, "GAD-B")].id, shipped_quantity=1, delivered_quantity=0),
            ShipmentItem(tenant_id=tenant_id, order_id=partial_ship_id, shipment_id=ship_1006_b.id, order_item_id=item_by_order_sku[(partial_ship_id, "GAD-B")].id, shipped_quantity=1, delivered_quantity=0),
            ShipmentItem(tenant_id=tenant_id, order_id=partial_delivery_id, shipment_id=ship_1007.id, order_item_id=item_by_order_sku[(partial_delivery_id, "WID-A")].id, shipped_quantity=2, delivered_quantity=1),
        ])
        s.add_all([
            ShipmentEvent(tenant_id=tenant_id, shipment_id=ship_1001.id, event_type="picked_up", description="Picked up", location="Warehouse", occurred_at=now - timedelta(days=1)),
            ShipmentEvent(tenant_id=tenant_id, shipment_id=ship_1001.id, event_type="in_transit", description="In transit", location="Hub", occurred_at=now - timedelta(hours=12)),
            ShipmentEvent(tenant_id=tenant_id, shipment_id=ship_1002.id, event_type="picked_up", description="Picked up", location="Warehouse", occurred_at=now - timedelta(days=4)),
            ShipmentEvent(tenant_id=tenant_id, shipment_id=ship_1002.id, event_type="in_transit", description="In transit", location="Hub", occurred_at=now - timedelta(days=3)),
            ShipmentEvent(tenant_id=tenant_id, shipment_id=ship_1002.id, event_type="delivered", description="Delivered", location="Customer", occurred_at=now - timedelta(days=2)),
            ShipmentEvent(tenant_id=tenant_id, shipment_id=ship_1007.id, event_type="partial_delivery", description="Partial delivery", location="Customer", occurred_at=now - timedelta(hours=6)),
        ])
        s.flush()

        ship_1001_id = ship_1001.id
        ship_1002_id = ship_1002.id
        ship_foreign_id = ship_foreign.id
        ship_1006_a_id = ship_1006_a.id
        ship_1006_b_id = ship_1006_b.id
        ship_1007_id = ship_1007.id

    user = SimpleNamespace(
        id=customer_id, customer_id=customer_identity_id, tenant_id=tenant_id, role="customer",
        other_user=SimpleNamespace(id=other_tenant_customer_id, customer_id=other_tenant_customer_identity_id, tenant_id=other_tenant_id, role="customer"),
        order_id=order_id, other_order_id=other_order_id, foreign_order_id=foreign_order_id,
        partial_ship_id=partial_ship_id, partial_delivery_id=partial_delivery_id,
        shipment_1001_id=ship_1001_id, shipment_1002_id=ship_1002_id,
        shipment_foreign_id=ship_foreign_id, shipment_1006_a_id=ship_1006_a_id,
        shipment_1006_b_id=ship_1006_b_id, shipment_1007_id=ship_1007_id,
    )
    yield user
    with owner.begin() as conn:
        _cleanup_tenant_rows(conn, [tenant_id, other_tenant_id])


@pytest.fixture
def api_data():
    """API test data: dedicated tenant/users with real password hashes."""
    owner = create_engine(settings.database_url)
    tenant_id = uuid4()
    slug = f"apitest{tenant_id.hex[:8]}"
    email_customer = f"customer@{slug}.com"
    email_linked_customer = f"linked-customer@{slug}.com"
    email_other_customer = f"other-customer@{slug}.com"
    email_agent = f"agent@{slug}.com"
    email_lead = f"lead@{slug}.com"
    password = "ApiTestPass123!"
    password_hash = hasher.hash(password)

    customer_user_id = uuid4()
    linked_customer_user_id = uuid4()
    other_customer_user_id = uuid4()
    customer_id = uuid4()
    other_customer_id = uuid4()
    agent_id = uuid4()
    lead_id = uuid4()
    order_id = uuid4()

    with Session(owner, expire_on_commit=False) as s, s.begin():
        s.add(
            Tenant(
                id=tenant_id,
                name="ApiTest",
                slug=slug,
                refund_window_days=7,
                refund_agent_limit=10000,
            )
        )
        s.flush()
        s.add_all([
            Customer(
                id=customer_id,
                tenant_id=tenant_id,
                customer_number=f"LEGACY-{customer_id.hex}",
                customer_type="retail",
            ),
            Customer(
                id=other_customer_id,
                tenant_id=tenant_id,
                customer_number=f"LEGACY-{other_customer_id.hex}",
                customer_type="retail",
            ),
        ])
        s.flush()
        s.add_all(
            [
                User(
                    id=customer_user_id,
                    tenant_id=tenant_id,
                    email=email_customer,
                    password_hash=password_hash,
                    role="customer",
                    customer_type="retail",
                    customer_id=customer_id,
                ),
                User(
                    id=linked_customer_user_id,
                    tenant_id=tenant_id,
                    email=email_linked_customer,
                    password_hash=password_hash,
                    role="customer",
                    customer_type="retail",
                    customer_id=customer_id,
                ),
                User(
                    id=other_customer_user_id,
                    tenant_id=tenant_id,
                    email=email_other_customer,
                    password_hash=password_hash,
                    role="customer",
                    customer_type="retail",
                    customer_id=other_customer_id,
                ),
                User(
                    id=agent_id,
                    tenant_id=tenant_id,
                    email=email_agent,
                    password_hash=password_hash,
                    role="support_agent",
                ),
                User(
                    id=lead_id,
                    tenant_id=tenant_id,
                    email=email_lead,
                    password_hash=password_hash,
                    role="support_lead",
                ),
            ]
        )
        s.flush()
        s.add(
            Order(
                id=order_id,
                tenant_id=tenant_id,
                customer_id=customer_id,
                order_number=f"{slug}-1001",
                status="shipped",
                amount=Decimal("49.99"),
            )
        )
        order_id_captured = order_id

    yield SimpleNamespace(
        tenant_id=tenant_id,
        tenant_slug=slug,
        customer_email=email_customer,
        linked_customer_email=email_linked_customer,
        other_customer_email=email_other_customer,
        agent_email=email_agent,
        lead_email=email_lead,
        password=password,
        customer_id=customer_id,
        customer_user_id=customer_user_id,
        linked_customer_user_id=linked_customer_user_id,
        other_customer_id=other_customer_id,
        other_customer_user_id=other_customer_user_id,
        agent_id=agent_id,
        lead_id=lead_id,
        order_id=order_id_captured,
    )

    with owner.begin() as conn:
        _cleanup_tenant_rows(conn, [tenant_id, tenant_id])

