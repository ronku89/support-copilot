import json
from types import SimpleNamespace
from uuid import uuid4

import pytest
from sqlalchemy import delete, create_engine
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
    order_id, other_order_id, foreign_order_id = uuid4(), uuid4(), uuid4()

    with Session(owner) as s, s.begin():
        s.add_all([
            Tenant(id=tenant_id, name="Test", slug=tenant_id.hex),
            Tenant(id=other_tenant_id, name="Other", slug=other_tenant_id.hex),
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
                  order_number="TEST-1002", status="delivered", amount=999),
            Order(id=foreign_order_id, tenant_id=other_tenant_id,
                  customer_id=other_tenant_customer_id,
                  order_number="FOREIGN-1001", status="shipped", amount=500),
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
    tools = get_tools(support_data)

    result = json.loads(
        tools["lookup_order"].invoke({"order_number": "TEST-1001"})
    )

    assert result["found"] is True
    assert result["status"] == "shipped"


def test_customer_cannot_lookup_another_customers_order(support_data):
    tools = get_tools(support_data)

    result = json.loads(
        tools["lookup_order"].invoke({"order_number": "TEST-1002"})
    )

    assert result["found"] is False


def test_customer_cannot_lookup_other_tenant_order(support_data):
    tools = get_tools(support_data)

    result = json.loads(
        tools["lookup_order"].invoke({"order_number": "FOREIGN-1001"})
    )

    assert result["found"] is False


def test_create_refund_request(support_data):
    tools = get_tools(support_data)

    result = json.loads(
        tools["create_refund_request"].invoke({
            "order_number": "TEST-1001",
            "reason": "Product arrived damaged",
        })
    )

    assert result["created"] is True
    assert result["status"] == "pending"
    assert result["amount"] == "1499.00"


def test_duplicate_pending_refund_is_blocked(support_data):
    tools = get_tools(support_data)
    payload = {
        "order_number": "TEST-1001",
        "reason": "Product arrived damaged",
    }

    first = json.loads(tools["create_refund_request"].invoke(payload))
    second = json.loads(tools["create_refund_request"].invoke(payload))

    assert first["created"] is True
    assert second["created"] is False
    assert "already exists" in second["message"]


def test_empty_refund_reason_is_rejected(support_data):
    tools = get_tools(support_data)

    result = json.loads(
        tools["create_refund_request"].invoke({
            "order_number": "TEST-1001",
            "reason": " ",
        })
    )

    assert result["created"] is False



def test_approved_refund_cannot_be_requested_again(support_data):
    refund = get_tools(support_data)["create_refund_request"]
    payload = {"order_number": "TEST-1001", "reason": "Damaged"}
    assert json.loads(refund.invoke(payload))["created"] is True
    with owner.begin() as conn:
        conn.execute(RefundRequest.__table__.update()
                     .where(RefundRequest.tenant_id == support_data.tenant_id)
                     .values(status="approved"))
    assert json.loads(refund.invoke(payload))["created"] is False
