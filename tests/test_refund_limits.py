from decimal import Decimal
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.security import create_token
from app.db.models import (
    AuditLog,
    Customer,
    Order,
    RefundRequest,
    Tenant,
    User,
)
from app.main import app
from test_support_tools import owner

client = TestClient(app)


@pytest.fixture
def limit_data():
    tenant_a = uuid4()
    tenant_b = uuid4()
    customer_a = uuid4()
    customer_identity_a = uuid4()
    agent_a = uuid4()
    lead_a = uuid4()
    admin_a = uuid4()
    customer_b = uuid4()
    customer_identity_b = uuid4()
    agent_b = uuid4()
    order_small = uuid4()
    order_mid = uuid4()
    order_large = uuid4()
    order_b_mid = uuid4()
    order_self = uuid4()
    refund_small = uuid4()
    refund_mid = uuid4()
    refund_large = uuid4()
    refund_b_mid = uuid4()
    refund_self = uuid4()

    with Session(owner) as s, s.begin():
        s.add_all([
            Tenant(id=tenant_a, name="LimitA", slug=tenant_a.hex, refund_window_days=7, refund_agent_limit=Decimal("500.00")),
            Tenant(id=tenant_b, name="LimitB", slug=tenant_b.hex, refund_window_days=14, refund_agent_limit=Decimal("1000.00")),
        ])
        s.flush()
        s.add_all([
            Customer(id=customer_identity_a, tenant_id=tenant_a, customer_number=f"LIMIT-{tenant_a.hex}", customer_type="retail"),
            Customer(id=customer_identity_b, tenant_id=tenant_b, customer_number=f"LIMIT-{tenant_b.hex}", customer_type="retail"),
        ])
        s.flush()
        s.add_all([
            User(id=customer_a, tenant_id=tenant_a, customer_id=customer_identity_a, email=f"{customer_a}@test.com", password_hash="x", role="customer", customer_type="retail"),
            User(id=agent_a, tenant_id=tenant_a, email=f"{agent_a}@test.com", password_hash="x", role="support_agent"),
            User(id=lead_a, tenant_id=tenant_a, email=f"{lead_a}@test.com", password_hash="x", role="support_lead"),
            User(id=admin_a, tenant_id=tenant_a, email=f"{admin_a}@test.com", password_hash="x", role="admin"),
            User(id=customer_b, tenant_id=tenant_b, customer_id=customer_identity_b, email=f"{customer_b}@test.com", password_hash="x", role="customer", customer_type="retail"),
            User(id=agent_b, tenant_id=tenant_b, email=f"{agent_b}@test.com", password_hash="x", role="support_agent"),
        ])
        s.flush()
        s.add_all([
            Order(id=order_small, tenant_id=tenant_a, customer_id=customer_identity_a, order_number="LIM-A-SMALL", status="delivered", amount=Decimal("100.00")),
            Order(id=order_mid, tenant_id=tenant_a, customer_id=customer_identity_a, order_number="LIM-A-MID", status="delivered", amount=Decimal("600.00")),
            Order(id=order_large, tenant_id=tenant_a, customer_id=customer_identity_a, order_number="LIM-A-LARGE", status="delivered", amount=Decimal("1500.00")),
            Order(id=order_b_mid, tenant_id=tenant_b, customer_id=customer_identity_b, order_number="LIM-B-MID", status="delivered", amount=Decimal("600.00")),
            Order(id=order_self, tenant_id=tenant_a, customer_id=customer_identity_a, order_number="LIM-A-SELF", status="delivered", amount=Decimal("100.00")),
        ])
        s.flush()
        s.add_all([
            RefundRequest(id=refund_small, tenant_id=tenant_a, order_id=order_small, requested_by=customer_a, amount=Decimal("100.00"), reason="Damaged", status="pending"),
            RefundRequest(id=refund_mid, tenant_id=tenant_a, order_id=order_mid, requested_by=customer_a, amount=Decimal("600.00"), reason="Damaged", status="pending"),
            RefundRequest(id=refund_large, tenant_id=tenant_a, order_id=order_large, requested_by=customer_a, amount=Decimal("1500.00"), reason="Damaged", status="pending"),
            RefundRequest(id=refund_b_mid, tenant_id=tenant_b, order_id=order_b_mid, requested_by=customer_b, amount=Decimal("600.00"), reason="Damaged", status="pending"),
            RefundRequest(id=refund_self, tenant_id=tenant_a, order_id=order_self, requested_by=lead_a, amount=Decimal("100.00"), reason="Damaged", status="pending"),
        ])

    def hdr(user_id, tenant_id):
        return {"Authorization": f"Bearer {create_token(str(user_id), str(tenant_id))}"}

    yield {
        "agent_a": hdr(agent_a, tenant_a),
        "lead_a": hdr(lead_a, tenant_a),
        "admin_a": hdr(admin_a, tenant_a),
        "agent_b": hdr(agent_b, tenant_b),
        "refund_small": refund_small,
        "refund_mid": refund_mid,
        "refund_large": refund_large,
        "refund_b_mid": refund_b_mid,
        "refund_self": refund_self,
        "tenant_a": tenant_a,
        "tenant_b": tenant_b,
    }

    with owner.begin() as conn:
        conn.execute(delete(RefundRequest).where(RefundRequest.tenant_id.in_([tenant_a, tenant_b])))
        conn.execute(delete(AuditLog).where(AuditLog.tenant_id.in_([tenant_a, tenant_b])))
        conn.execute(delete(Order).where(Order.tenant_id.in_([tenant_a, tenant_b])))
        conn.execute(delete(User).where(User.tenant_id.in_([tenant_a, tenant_b])))
        conn.execute(delete(Customer).where(Customer.tenant_id.in_([tenant_a, tenant_b])))
        conn.execute(delete(Tenant).where(Tenant.id.in_([tenant_a, tenant_b])))


def _decide(refund_id, headers, approved=True):
    return client.post(
        f"/refunds/{refund_id}/decision",
        headers=headers,
        json={"approved": approved},
    )


def test_support_agent_approves_under_limit(limit_data):
    r = _decide(limit_data["refund_small"], limit_data["agent_a"])
    assert r.status_code == 200, r.text
    assert "approved" in r.json()["message"]


def test_support_agent_rejected_above_limit(limit_data):
    r = _decide(limit_data["refund_mid"], limit_data["agent_a"])
    assert r.status_code == 403, r.text
    assert "limit" in r.text.lower()


def test_support_lead_approves_above_limit(limit_data):
    r = _decide(limit_data["refund_mid"], limit_data["lead_a"])
    assert r.status_code == 200, r.text
    assert "approved" in r.json()["message"]


def test_support_lead_approves_far_above_limit(limit_data):
    r = _decide(limit_data["refund_large"], limit_data["lead_a"])
    assert r.status_code == 200, r.text


def test_admin_cannot_approve_refund(limit_data):
    r = _decide(limit_data["refund_small"], limit_data["admin_a"])
    assert r.status_code == 403, r.text


def test_support_lead_self_review_blocked(limit_data):
    # lead's own refund request cannot be approved by that lead
    r = _decide(limit_data["refund_self"], limit_data["lead_a"])
    assert r.status_code == 403, r.text
    assert "own" in r.text.lower()


def test_agent_limit_is_per_tenant(limit_data):
    # tenant B agent limit = 1000, $600 refund should pass
    r = _decide(limit_data["refund_b_mid"], limit_data["agent_b"])
    assert r.status_code == 200, r.text
    assert "approved" in r.json()["message"]


def test_already_reviewed_returns_409(limit_data):
    first = _decide(limit_data["refund_small"], limit_data["agent_a"])
    assert first.status_code == 200
    second = _decide(limit_data["refund_small"], limit_data["agent_a"])
    assert second.status_code == 409, second.text
