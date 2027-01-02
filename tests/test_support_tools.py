import json
import pytest

from sqlalchemy import create_engine, select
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


def test_other_tenant_30_day_refund_window(support_data):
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
        customer_id=None,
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
        customer_id=None,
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
        customer_id=None,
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
        customer_id=None,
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
        customer_id=None,
        role="super_admin",
    )
    with pytest.raises(PermissionError, match="role"):
        build_support_tools(unknown)


def test_support_agent_cannot_create_refund_request(support_data):
    agent = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        customer_id=None,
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
        customer_id=None,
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


def test_customer_can_create_support_case(support_data):
    result = json.loads(
        get_tools(support_data)["create_support_case"].invoke({
            "subject": "Damaged item",
            "description": "The item arrived broken.",
        })
    )
    assert result["created"] is True
    assert result["case_number"].startswith("CASE-")
    assert result["status"] == "open"


def test_customer_can_create_case_linked_to_own_order(support_data):
    result = json.loads(
        get_tools(support_data)["create_support_case"].invoke({
            "subject": "Late delivery",
            "description": "The parcel is late.",
            "order_number": "TEST-1001",
        })
    )
    assert result["created"] is True
    from app.db.models import SupportCase
    with Session(owner) as s:
        case = s.get(SupportCase, result["case_id"])
        assert case is not None
        assert str(case.order_id) == str(support_data.order_id)


def test_customer_cannot_link_other_customers_order(support_data):
    result = json.loads(
        get_tools(support_data)["create_support_case"].invoke({
            "subject": "Other order",
            "description": "Trying to link someone else order.",
            "order_number": "TEST-1002",
        })
    )
    assert result["created"] is False
    assert "not found" in result["message"].lower()


def test_customer_cannot_link_other_tenant_order(support_data):
    result = json.loads(
        get_tools(support_data)["create_support_case"].invoke({
            "subject": "Foreign order",
            "description": "Trying to link a foreign tenant order.",
            "order_number": "FOREIGN-1001",
        })
    )
    assert result["created"] is False


def test_support_agent_cannot_create_support_case(support_data):
    agent = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        customer_id=None,
        role="support_agent",
    )
    result = json.loads(
        get_tools(agent)["create_support_case"].invoke({
            "subject": "Agent case",
            "description": "Agent should not create cases.",
        })
    )
    assert result["created"] is False
    assert "customer" in result["message"].lower()


def test_admin_cannot_create_support_case(support_data):
    admin = SimpleNamespace(
        id=support_data.id,
        tenant_id=support_data.tenant_id,
        customer_id=None,
        role="admin",
    )
    result = json.loads(
        get_tools(admin)["create_support_case"].invoke({
            "subject": "Admin case",
            "description": "Admin should not create cases.",
        })
    )
    assert result["created"] is False


def test_empty_case_subject_or_description_rejected(support_data):
    tool = get_tools(support_data)["create_support_case"]
    for subject, description in [("", "desc"), ("subj", ""), ("   ", "   ")]:
        result = json.loads(tool.invoke({"subject": subject, "description": description}))
        assert result["created"] is False


def test_case_subject_description_pii_redacted(support_data):
    result = json.loads(
        get_tools(support_data)["create_support_case"].invoke({
            "subject": "Contact me",
            "description": "Reach me at person@example.com or 9876543210",
        })
    )
    assert result["created"] is True
    from app.db.models import SupportCase
    with Session(owner) as s:
        case = s.get(SupportCase, result["case_id"])
        assert "[EMAIL]" in case.description
        assert "[PHONE]" in case.description
        assert "person@example.com" not in case.description
        assert "9876543210" not in case.description


def test_duplicate_support_case_is_deduplicated(support_data):
    tool = get_tools(support_data)["create_support_case"]
    payload = {
        "subject": "Damaged item",
        "description": "The item arrived broken.",
        "order_number": "TEST-1001",
    }
    first = json.loads(tool.invoke(payload))
    assert first["created"] is True
    assert not first.get("deduplicated")

    second = json.loads(tool.invoke(payload))
    assert second["created"] is True
    assert second["deduplicated"] is True
    assert second["case_id"] == first["case_id"]

    from app.db.models import SupportCase
    with Session(owner) as s:
        rows = s.scalars(
            select(SupportCase).where(SupportCase.subject == "Damaged item")
        ).all()
        assert len(rows) == 1


def test_different_subject_creates_new_case(support_data):
    tool = get_tools(support_data)["create_support_case"]
    first = json.loads(tool.invoke({
        "subject": "First issue",
        "description": "First description.",
    }))
    second = json.loads(tool.invoke({
        "subject": "Second issue",
        "description": "Second description.",
    }))
    assert first["created"] is True
    assert second["created"] is True
    assert second["case_id"] != first["case_id"]
    assert not second.get("deduplicated")


def test_dedupe_does_not_cross_customer_or_tenant(support_data):
    from app.db.models import SupportCase
    from uuid import uuid4

    tool = get_tools(support_data)["create_support_case"]
    first = json.loads(tool.invoke({
        "subject": "Damaged item",
        "description": "The item arrived broken.",
    }))
    assert first["created"] is True

    other_customer = SimpleNamespace(
        id=uuid4(),
        customer_id=uuid4(),
        tenant_id=support_data.tenant_id,
        role="customer",
    )
    with Session(owner) as s, s.begin():
        from app.db.models import Customer, User
        s.add(Customer(
            id=other_customer.customer_id,
            tenant_id=support_data.tenant_id,
            customer_number=f"TEST-{other_customer.customer_id.hex}",
            customer_type="retail",
        ))
        s.flush()
        s.add(User(
            id=other_customer.id,
            tenant_id=support_data.tenant_id,
            email=f"other-{other_customer.id.hex}@test.com",
            password_hash="x",
            role="customer",
            customer_type="retail",
            customer_id=other_customer.customer_id,
        ))

    try:
        other_result = json.loads(
            get_tools(other_customer)["create_support_case"].invoke({
                "subject": "Damaged item",
                "description": "Same subject, different customer.",
            })
        )
        assert other_result["created"] is True
        assert other_result["case_id"] != first["case_id"]
        assert not other_result.get("deduplicated")

        with Session(owner) as s:
            rows = s.scalars(select(SupportCase).where(
                SupportCase.subject == "Damaged item")).all()
            assert len(rows) >= 2
    finally:
        from app.db.models import AuditLog, Customer, SupportCase, User as _User
        from sqlalchemy import delete as _delete
        with owner.begin() as conn:
            conn.execute(_delete(AuditLog).where(AuditLog.user_id == other_customer.id))
            conn.execute(_delete(SupportCase).where(
                SupportCase.customer_id == other_customer.customer_id
            ))
            conn.execute(_delete(_User).where(_User.id == other_customer.id))
            conn.execute(_delete(Customer).where(
                Customer.id == other_customer.customer_id
            ))
