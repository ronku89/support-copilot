from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.agent.graph import Route
from app.core.security import create_token
from app.db.models import Conversation, Message, Order, User
from app.main import app
from test_support_tools import owner, support_data

client = TestClient(app)


@pytest.fixture
def people(support_data, monkeypatch):
    monkeypatch.setattr("app.api.chat.classify", lambda q: Route(
        intent="refund", order_number="TEST-1001", reason="Damaged"))

    with Session(owner) as s, s.begin():
        order = s.scalar(select(Order).where(Order.order_number == "TEST-1001"))
        order.status = "delivered"
        order.delivered_at = datetime.now(timezone.utc) - timedelta(days=2)
    agent_id = uuid4()
    with Session(owner) as s, s.begin():
        s.add(User(id=agent_id, tenant_id=support_data.tenant_id,
                   email="agent@test.com", password_hash="x", role="support_agent"))

    def headers(user_id):
        token = create_token(str(user_id), str(support_data.tenant_id))
        return {"Authorization": f"Bearer {token}"}

    yield headers(support_data.id), headers(agent_id)
    with owner.begin() as conn:
        for model in (Message, Conversation):
            conn.execute(delete(model).where(model.tenant_id == support_data.tenant_id))


def test_refund_flow_over_api(people):
    customer, agent = people
    reply = client.post("/chat", headers=customer, json={"message": "Refund please"})
    assert reply.status_code == 200, reply.text
    assert reply.json()["status"] == "pending_approval"
    url = f"/refunds/{reply.json()['refund_id']}/decision"

    assert client.post(url, headers=customer, json={"approved": True}).status_code == 403
    done = client.post(url, headers=agent, json={"approved": True})
    assert done.status_code == 200, done.text
    assert "approved" in done.json()["message"]
    assert client.post(url, headers=agent, json={"approved": True}).status_code == 409


def test_refund_without_paused_workflow_can_be_reviewed(people, support_data):
    import json

    from app.agent.tools.support import build_support_tools

    _, agent = people
    tool = {t.name: t for t in build_support_tools(support_data)}["create_refund_request"]
    created = json.loads(tool.invoke({"order_number": "TEST-1001", "reason": "Damaged"}))
    url = f"/refunds/{created['refund_request_id']}/decision"

    done = client.post(url, headers=agent, json={"approved": False})
    assert done.status_code == 200, done.text
    assert "rejected" in done.json()["message"]
