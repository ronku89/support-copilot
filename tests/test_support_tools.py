import json
import pytest

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.core.config import settings
from app.agent.tools.support import build_support_tools
from app.db.models import RefundRequest
from types import SimpleNamespace


owner = create_engine(settings.database_url)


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
    result = json.loads(
        get_tools(support_data.other_user)["create_refund_request"].invoke({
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


def test_refund_reason_pii_is_redacted_before_storage(support_data):
    from app.db.models import RefundRequest

    result = json.loads(
        get_tools(support_data)["create_refund_request"].invoke({
            "order_number": "TEST-1003",
            "reason": "Damaged item. Contact me at person@example.com or 9876543210",
        })
    )
    assert result["created"] is True

    with Session(owner) as session:
        request = session.get(RefundRequest, result["refund_request_id"])
        assert "[EMAIL]" in request.reason
        assert "[PHONE]" in request.reason
        assert "person@example.com" not in request.reason
        assert "9876543210" not in request.reason



def test_support_agent_can_lookup_any_order_in_own_tenant(support_data):
    agent = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        role="support_agent",
    )
    result = json.loads(
        get_tools(agent)["lookup_order"].invoke(
            {"order_number": "TEST-1002"}
        )
    )
    assert result["found"] is True


def test_admin_can_lookup_any_order_in_own_tenant(support_data):
    admin = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        role="admin",
    )
    result = json.loads(
        get_tools(admin)["lookup_order"].invoke(
            {"order_number": "TEST-1002"}
        )
    )
    assert result["found"] is True


def test_support_agent_cannot_lookup_other_tenant_order(support_data):
    agent = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        role="support_agent",
    )
    result = json.loads(
        get_tools(agent)["lookup_order"].invoke(
            {"order_number": "FOREIGN-1001"}
        )
    )
    assert result["found"] is False


def test_support_agent_can_view_any_tracking_in_own_tenant(support_data):
    agent = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        role="support_agent",
    )
    result = json.loads(
        get_tools(agent)["get_tracking_history"].invoke(
            {"tracking_number": "TEST-TRK-1002"}
        )
    )
    assert result["found"] is True


def test_customer_cannot_view_another_customers_tracking(support_data):
    result = json.loads(
        get_tools(support_data)["get_tracking_history"].invoke(
            {"tracking_number": "TEST-TRK-1002"}
        )
    )
    assert result["found"] is False


def test_unknown_role_is_rejected(support_data):
    unknown = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        role="super_admin",
    )
    with pytest.raises(PermissionError, match="role"):
        build_support_tools(unknown)


def test_support_agent_cannot_create_refund_request(support_data):
    agent = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        role="support_agent",
    )
    result = json.loads(
        get_tools(agent)["create_refund_request"].invoke({
            "order_number": "TEST-1003",
            "reason": "Damaged",
        })
    )
    assert result["created"] is False
    assert "customer" in result["message"].lower()


def test_admin_cannot_create_refund_request(support_data):
    admin = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        role="admin",
    )
    result = json.loads(
        get_tools(admin)["create_refund_request"].invoke({
            "order_number": "TEST-1003",
            "reason": "Damaged",
        })
    )
    assert result["created"] is False
    assert "customer" in result["message"].lower()
