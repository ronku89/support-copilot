from datetime import datetime, timedelta, timezone
import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import delete, create_engine, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.agent.tools.support import build_support_tools
from app.db.models import AuditLog, Order, RefundRequest, Tenant, User


owner = create_engine(settings.database_url)


@pytest.fixture
def support_data():
    tenant_id, other_tenant_id = uuid4(), uuid4()
    customer_id, other_customer_id = uuid4(), uuid4()
    other_tenant_customer_id = uuid4()
    order_ids = [uuid4() for _ in range(6)]
    order_id, other_order_id, foreign_order_id, eligible_id, expired_id, missing_date_id = order_ids

    now = datetime.now(timezone.utc)

    with Session(owner) as s, s.begin():
        s.add_all([
            Tenant(
                id=tenant_id, name="Test", slug=tenant_id.hex,
                refund_window_days=7,
            ),
            Tenant(
                id=other_tenant_id, name="Other", slug=other_tenant_id.hex,
                refund_window_days=30,
            ),
        ])
        s.flush()

        s.add_all([
            User(id=customer_id, tenant_id=tenant_id, email=f"{customer_id}@test.com",
                 password_hash="x", role="customer"),
            User(id=other_customer_id, tenant_id=tenant_id, email=f"{other_customer_id}@test.com",
                 password_hash="x", role="customer"),
            User(id=other_tenant_customer_id, tenant_id=other_tenant_id,
                 email=f"{other_tenant_customer_id}@test.com",
                 password_hash="x", role="customer"),
        ])
        s.flush()

        s.add_all([
            Order(id=order_id, tenant_id=tenant_id, customer_id=customer_id,
                  order_number="TEST-1001", status="shipped", amount=1499),
            Order(id=other_order_id, tenant_id=tenant_id, customer_id=other_customer_id,
                  order_number="TEST-1002", status="delivered", amount=999,
                  delivered_at=now - timedelta(days=2)),
            Order(id=foreign_order_id, tenant_id=other_tenant_id,
                  customer_id=other_tenant_customer_id,
                  order_number="FOREIGN-1001", status="delivered", amount=500,
                  delivered_at=now - timedelta(days=20)),
            Order(id=eligible_id, tenant_id=tenant_id, customer_id=customer_id,
                  order_number="TEST-1003", status="delivered", amount=1499,
                  delivered_at=now - timedelta(days=2)),
            Order(id=expired_id, tenant_id=tenant_id, customer_id=customer_id,
                  order_number="TEST-1004", status="delivered", amount=1499,
                  delivered_at=now - timedelta(days=10)),
            Order(id=missing_date_id, tenant_id=tenant_id, customer_id=customer_id,
                  order_number="TEST-1005", status="delivered", amount=1499,
                  delivered_at=None),
        ])

    user = SimpleNamespace(
        id=customer_id,
        tenant_id=tenant_id,
        role="customer",
    )

    yield user

    with owner.begin() as conn:
        conn.execute(delete(AuditLog).where(AuditLog.tenant_id.in_(
            [tenant_id, other_tenant_id])))
        conn.execute(delete(RefundRequest).where(RefundRequest.tenant_id.in_(
            [tenant_id, other_tenant_id])))
        conn.execute(delete(Order).where(Order.tenant_id.in_(
            [tenant_id, other_tenant_id])))
        conn.execute(delete(User).where(User.tenant_id.in_(
            [tenant_id, other_tenant_id])))
        conn.execute(delete(Tenant).where(Tenant.id.in_(
            [tenant_id, other_tenant_id])))


def get_tools(user):
    tools = build_support_tools(user)
    return {tool.name: tool for tool in tools}


def test_lookup_own_order(support_data):
    result = json.loads(
        get_tools(support_data)["lookup_order"].invoke(
            {"order_number": "TEST-1001"}
        )
    )
    assert result["found"] is True
    assert result["status"] == "shipped"


def test_customer_cannot_lookup_another_customers_order(support_data):
    result = json.loads(
        get_tools(support_data)["lookup_order"].invoke(
            {"order_number": "TEST-1002"}
        )
    )
    assert result["found"] is False


def test_customer_cannot_lookup_other_tenant_order(support_data):
    result = json.loads(
        get_tools(support_data)["lookup_order"].invoke(
            {"order_number": "FOREIGN-1001"}
        )
    )
    assert result["found"] is False


def test_create_refund_request(support_data):
    result = json.loads(
        get_tools(support_data)["create_refund_request"].invoke({
            "order_number": "TEST-1003",
            "reason": "Product arrived damaged",
        })
    )
    assert result["created"] is True
    assert result["status"] == "pending"
    assert result["amount"] == "1499.00"


def test_shipped_order_cannot_be_refunded(support_data):
    result = json.loads(
        get_tools(support_data)["create_refund_request"].invoke({
            "order_number": "TEST-1001",
            "reason": "No longer needed",
        })
    )
    assert result["created"] is False
    assert "delivered" in result["message"]


def test_expired_refund_window_is_blocked(support_data):
    result = json.loads(
        get_tools(support_data)["create_refund_request"].invoke({
            "order_number": "TEST-1004",
            "reason": "No longer needed",
        })
    )
    assert result["created"] is False
    assert "7 days" in result["message"]


def test_missing_delivery_date_is_blocked(support_data):
    result = json.loads(
        get_tools(support_data)["create_refund_request"].invoke({
            "order_number": "TEST-1005",
            "reason": "No longer needed",
        })
    )
    assert result["created"] is False
    assert "Delivery date is missing" in result["message"]


def test_globex_30_day_refund_window(support_data):
    other_user = SimpleNamespace(
        id=None,
        tenant_id=None,
        role="customer",
    )

    with Session(owner) as s:
        tenant = s.scalar(select(Tenant).where(Tenant.name == "Other"))
        customer = s.scalar(
            select(User).where(User.tenant_id == tenant.id)
        )
        other_user.id = customer.id
        other_user.tenant_id = tenant.id

    result = json.loads(
        get_tools(other_user)["create_refund_request"].invoke({
            "order_number": "FOREIGN-1001",
            "reason": "No longer needed",
        })
    )
    assert result["created"] is True


def test_duplicate_pending_refund_is_blocked(support_data):
    refund = get_tools(support_data)["create_refund_request"]
    payload = {"order_number": "TEST-1003", "reason": "Damaged"}

    first = json.loads(refund.invoke(payload))
    second = json.loads(refund.invoke(payload))

    assert first["created"] is True
    assert second["created"] is False
    assert "already exists" in second["message"]


def test_empty_refund_reason_is_rejected(support_data):
    result = json.loads(
        get_tools(support_data)["create_refund_request"].invoke({
            "order_number": "TEST-1001",
            "reason": " ",
        })
    )
    assert result["created"] is False


def test_approved_refund_cannot_be_requested_again(support_data):
    refund = get_tools(support_data)["create_refund_request"]
    payload = {"order_number": "TEST-1003", "reason": "Damaged"}

    assert json.loads(refund.invoke(payload))["created"] is True

    with owner.begin() as conn:
        conn.execute(
            RefundRequest.__table__.update()
            .where(RefundRequest.tenant_id == support_data.tenant_id)
            .values(status="approved")
        )

    assert json.loads(refund.invoke(payload))["created"] is False
