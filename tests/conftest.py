from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.redis import client
from app.db.models import AuditLog, Order, RefundRequest, Tenant, User


@pytest.fixture(autouse=True)
def clean_redis():
    for pattern in ("rl:*", "answer:*"):
        for key in client.scan_iter(pattern):
            client.delete(key)


@pytest.fixture
def support_data():
    owner = create_engine(settings.database_url)
    tenant_id, other_tenant_id = uuid4(), uuid4()
    customer_id, other_customer_id = uuid4(), uuid4()
    other_tenant_customer_id = uuid4()
    order_ids = [uuid4() for _ in range(6)]
    order_id, other_order_id, foreign_order_id, eligible_id, expired_id, missing_date_id = order_ids

    now = datetime.now(timezone.utc)

    with Session(owner) as s, s.begin():
        s.add_all(
            [
                Tenant(
                    id=tenant_id,
                    name="Test",
                    slug=tenant_id.hex,
                    refund_window_days=7,
                ),
                Tenant(
                    id=other_tenant_id,
                    name="Other",
                    slug=other_tenant_id.hex,
                    refund_window_days=30,
                ),
            ]
        )
        s.flush()

        s.add_all(
            [
                User(
                    id=customer_id,
                    tenant_id=tenant_id,
                    email=f"{customer_id}@test.com",
                    password_hash="x",
                    role="customer",
                ),
                User(
                    id=other_customer_id,
                    tenant_id=tenant_id,
                    email=f"{other_customer_id}@test.com",
                    password_hash="x",
                    role="customer",
                ),
                User(
                    id=other_tenant_customer_id,
                    tenant_id=other_tenant_id,
                    email=f"{other_tenant_customer_id}@test.com",
                    password_hash="x",
                    role="customer",
                ),
            ]
        )
        s.flush()

        s.add_all(
            [
                Order(
                    id=order_id,
                    tenant_id=tenant_id,
                    customer_id=customer_id,
                    order_number="TEST-1001",
                    status="shipped",
                    amount=1499,
                ),
                Order(
                    id=other_order_id,
                    tenant_id=tenant_id,
                    customer_id=other_customer_id,
                    order_number="TEST-1002",
                    status="delivered",
                    amount=999,
                    delivered_at=now - timedelta(days=2),
                ),
                Order(
                    id=foreign_order_id,
                    tenant_id=other_tenant_id,
                    customer_id=other_tenant_customer_id,
                    order_number="FOREIGN-1001",
                    status="delivered",
                    amount=500,
                    delivered_at=now - timedelta(days=20),
                ),
                Order(
                    id=eligible_id,
                    tenant_id=tenant_id,
                    customer_id=customer_id,
                    order_number="TEST-1003",
                    status="delivered",
                    amount=1499,
                    delivered_at=now - timedelta(days=2),
                ),
                Order(
                    id=expired_id,
                    tenant_id=tenant_id,
                    customer_id=customer_id,
                    order_number="TEST-1004",
                    status="delivered",
                    amount=1499,
                    delivered_at=now - timedelta(days=10),
                ),
                Order(
                    id=missing_date_id,
                    tenant_id=tenant_id,
                    customer_id=customer_id,
                    order_number="TEST-1005",
                    status="delivered",
                    amount=1499,
                    delivered_at=None,
                ),
            ]
        )

    user = SimpleNamespace(
        id=customer_id,
        tenant_id=tenant_id,
        role="customer",
        other_user=SimpleNamespace(
            id=other_tenant_customer_id,
            tenant_id=other_tenant_id,
            role="customer",
        ),
    )

    yield user

    with owner.begin() as conn:
        conn.execute(delete(AuditLog).where(AuditLog.tenant_id.in_([tenant_id, other_tenant_id])))
        conn.execute(
            delete(RefundRequest).where(RefundRequest.tenant_id.in_([tenant_id, other_tenant_id]))
        )
        conn.execute(delete(Order).where(Order.tenant_id.in_([tenant_id, other_tenant_id])))
        conn.execute(delete(User).where(User.tenant_id.in_([tenant_id, other_tenant_id])))

        thread_ids = (
            conn.execute(
                text("""
            SELECT thread_id
            FROM checkpoint_thread_owners
            WHERE tenant_id IN (:tenant_id, :other_tenant_id)
        """),
                {
                    "tenant_id": tenant_id,
                    "other_tenant_id": other_tenant_id,
                },
            )
            .scalars()
            .all()
        )

        for thread_id in thread_ids:
            for table in ("checkpoint_writes", "checkpoint_blobs", "checkpoints"):
                conn.execute(
                    text(f"DELETE FROM {table} WHERE thread_id = :tid"),
                    {"tid": thread_id},
                )

        conn.execute(
            text("""
            DELETE FROM checkpoint_thread_owners
            WHERE tenant_id IN (:tenant_id, :other_tenant_id)
        """),
            {
                "tenant_id": tenant_id,
                "other_tenant_id": other_tenant_id,
            },
        )

        conn.execute(delete(Tenant).where(Tenant.id.in_([tenant_id, other_tenant_id])))
