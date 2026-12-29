from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from sqlalchemy.orm import Session

from app.agent.graph import Route, build_graph
from app.db.models import RefundRequest, User
from test_support_tools import owner, support_data


def fake_router(question):
    return Route(intent="refund", order_number="TEST-1003", reason="Damaged")


def start_refund(user):
    graph = build_graph(InMemorySaver(), router=fake_router)
    config = {"configurable": {"thread_id": str(uuid4())}}
    result = graph.invoke({"question": "refund", "user_id": str(user.id),
                           "tenant_id": str(user.tenant_id), "role": user.role}, config)
    assert "__interrupt__" in result
    return graph, config, result["refund_id"]


def status_of(refund_id):
    with Session(owner) as s:
        return s.get(RefundRequest, refund_id).status


def test_refund_waits_for_support_agent(support_data):
    agent_id = uuid4()
    with Session(owner) as s, s.begin():
        s.add(User(id=agent_id, tenant_id=support_data.tenant_id,
                   email="agent@test.com", password_hash="x", role="support_agent"))
    graph, config, refund_id = start_refund(support_data)
    assert status_of(refund_id) == "pending"
    graph.invoke(Command(resume={"approved": True, "reviewer_id": str(agent_id)}), config)
    assert status_of(refund_id) == "approved"


def test_customer_cannot_approve(support_data):
    graph, config, refund_id = start_refund(support_data)
    with pytest.raises(PermissionError):
        graph.invoke(Command(resume={
            "approved": True, "reviewer_id": str(support_data.id)}), config)
    assert status_of(refund_id) == "pending"
