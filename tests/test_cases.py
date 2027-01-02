from uuid import uuid4

import pytest
from sqlalchemy.orm import Session

from app.db.models import Order, User
from app.db.session import tenant_session
from app.services import cases
from test_support_tools import owner


@pytest.fixture
def case_data(support_data):
    agent_id = uuid4()
    with Session(owner) as s, s.begin():
        s.add(User(id=agent_id, tenant_id=support_data.tenant_id,
                   email="case-agent@test.com", password_hash="x", role="support_agent"))
    with Session(owner) as s:
        other = s.get(Order, support_data.other_order_id)
        foreign = s.get(Order, support_data.foreign_order_id)
        ids = (other.customer_id, foreign.tenant_id)
    with tenant_session(support_data.tenant_id) as s:
        case = cases.create_case(
            s, support_data.tenant_id, support_data.customer_id, support_data.id,
            "Damaged item", "Box was broken", support_data.order_id,
        )
    return support_data, agent_id, ids[0], ids[1], case["id"]


def test_customer_sees_only_own_case(case_data):
    user, _, other_customer, _, case_id = case_data
    with tenant_session(user.tenant_id) as s:
        assert cases.get_case(s, user.tenant_id, case_id, user.customer_id)["status"] == "open"
        with pytest.raises(cases.CaseNotFoundError):
            cases.get_case(s, user.tenant_id, case_id, other_customer)
        assert cases.list_cases_for_user(s, user.tenant_id, other_customer) == []


def test_other_tenant_cannot_see_case(case_data):
    _, _, _, other_tenant, case_id = case_data
    with tenant_session(other_tenant) as s:
        with pytest.raises(cases.CaseNotFoundError):
            cases.get_case(s, other_tenant, case_id)


def test_case_cannot_use_another_customers_order(case_data):
    user, *_ = case_data
    with tenant_session(user.tenant_id) as s:
        with pytest.raises(cases.CaseValidationError):
            cases.create_case(
                s, user.tenant_id, user.customer_id, user.id,
                "x", "y", user.other_order_id,
            )


def test_customer_cannot_update_case(case_data):
    user, _, _, _, case_id = case_data
    with tenant_session(user.tenant_id) as s:
        with pytest.raises(cases.CaseValidationError):
            cases.update_case(s, user.tenant_id, case_id, user.id, status="closed")


def test_closing_a_resolved_case_keeps_resolved_time(case_data):
    user, agent, _, _, case_id = case_data
    with tenant_session(user.tenant_id) as s:
        resolved = cases.update_case(s, user.tenant_id, case_id, agent, status="resolved")
        closed = cases.update_case(s, user.tenant_id, case_id, agent, status="closed")
    assert closed["resolved_at"] == resolved["resolved_at"] is not None
