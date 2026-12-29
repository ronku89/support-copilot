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
from test_support_tools import owner

client = TestClient(app)


@pytest.fixture
def people(support_data, monkeypatch):
    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="refund", order_number="TEST-1001", reason="Damaged"),
    )

    with Session(owner) as s, s.begin():
        order = s.scalar(
            select(Order).where(
                Order.order_number == "TEST-1001", Order.tenant_id == support_data.tenant_id
            )
        )
        order.status = "delivered"
        order.delivered_at = datetime.now(timezone.utc) - timedelta(days=2)
    agent_id = uuid4()
    with Session(owner) as s, s.begin():
        s.add(
            User(
                id=agent_id,
                tenant_id=support_data.tenant_id,
                email="agent@test.com",
                password_hash="x",
                role="support_agent",
            )
        )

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
    assert reply.json()["status"] == "pending_approval", reply.json()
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


def test_refund_cannot_resume_another_refund_checkpoint(people, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from app.db.models import RefundRequest

    customer, agent = people

    reply = client.post(
        "/chat",
        headers=customer,
        json={"message": "Refund please"},
    )
    assert reply.status_code == 200, reply.text

    refund_id = reply.json()["refund_id"]
    thread_id = str(uuid4())

    with Session(owner) as s, s.begin():
        request = s.get(RefundRequest, refund_id)
        request.thread_id = thread_id

    class FakeGraph:
        def __init__(self):
            self.resumed = False

        def get_state(self, config):
            return SimpleNamespace(
                values={
                    "tenant_id": str(uuid4()),
                    "refund_id": str(refund_id),
                    "user_id": "different-user",
                },
                next=("approval",),
            )

        def invoke(self, command, config):
            self.resumed = True
            raise AssertionError("Unauthorized checkpoint was resumed")

    fake_graph = FakeGraph()

    monkeypatch.setattr(
        "app.api.refunds.checkpointer",
        lambda tenant_id: nullcontext(object()),
    )
    monkeypatch.setattr(
        "app.api.refunds.build_graph",
        lambda saver: fake_graph,
    )

    response = client.post(
        f"/refunds/{refund_id}/decision",
        headers=agent,
        json={"approved": True},
    )

    assert response.status_code == 403
    assert fake_graph.resumed is False


def test_missing_checkpoint_does_not_fallback_to_direct_approval(people, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    customer, agent = people

    reply = client.post(
        "/chat",
        headers=customer,
        json={"message": "Refund please"},
    )
    assert reply.status_code == 200, reply.text

    refund_id = reply.json()["refund_id"]

    with Session(owner) as s, s.begin():
        from app.db.models import RefundRequest

        request = s.get(RefundRequest, refund_id)
        request.thread_id = str(uuid4())

    class FakeGraph:
        def get_state(self, config):
            return SimpleNamespace(values={}, next=())

        def invoke(self, command, config):
            raise AssertionError("Missing checkpoint must not be resumed")

    monkeypatch.setattr(
        "app.api.refunds.checkpointer",
        lambda tenant_id: nullcontext(object()),
    )
    monkeypatch.setattr(
        "app.api.refunds.build_graph",
        lambda saver: FakeGraph(),
    )

    response = client.post(
        f"/refunds/{refund_id}/decision",
        headers=agent,
        json={"approved": True},
    )

    assert response.status_code == 409


def test_another_customer_cannot_resume_refund_checkpoint(people, support_data, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from app.db.models import RefundRequest

    customer, agent = people
    other_user_id = uuid4()

    with Session(owner) as s, s.begin():
        s.add(
            User(
                id=other_user_id,
                tenant_id=support_data.tenant_id,
                email="other-customer@test.com",
                password_hash="x",
                role="customer",
            )
        )

    other_customer = {
        "Authorization": f"Bearer {create_token(str(other_user_id), str(support_data.tenant_id))}"
    }

    reply = client.post(
        "/chat",
        headers=customer,
        json={"message": "Refund please"},
    )
    assert reply.status_code == 200, reply.text

    refund_id = reply.json()["refund_id"]

    with Session(owner) as s, s.begin():
        request = s.get(RefundRequest, refund_id)
        request.thread_id = str(uuid4())

    class FakeGraph:
        def get_state(self, config):
            return SimpleNamespace(
                values={
                    "tenant_id": str(support_data.tenant_id),
                    "refund_id": str(refund_id),
                    "user_id": str(support_data.id),
                },
                next=("approval",),
            )

        def invoke(self, command, config):
            raise AssertionError("Unauthorized checkpoint was resumed")

    monkeypatch.setattr(
        "app.api.refunds.checkpointer",
        lambda tenant_id: nullcontext(object()),
    )
    monkeypatch.setattr(
        "app.api.refunds.build_graph",
        lambda saver: FakeGraph(),
    )

    response = client.post(
        f"/refunds/{refund_id}/decision",
        headers=other_customer,
        json={"approved": True},
    )

    assert response.status_code == 403


def test_wrong_refund_id_cannot_resume_checkpoint(people, support_data, monkeypatch):
    from contextlib import nullcontext
    from types import SimpleNamespace

    from app.db.models import RefundRequest

    customer, agent = people

    reply = client.post("/chat", headers=customer, json={"message": "Refund please"})
    assert reply.status_code == 200, reply.text

    refund_id = reply.json()["refund_id"]

    with Session(owner) as s, s.begin():
        request = s.get(RefundRequest, refund_id)
        request.thread_id = str(uuid4())

    class FakeGraph:
        def get_state(self, config):
            return SimpleNamespace(
                values={
                    "tenant_id": str(support_data.tenant_id),
                    "refund_id": str(uuid4()),
                    "user_id": str(support_data.id),
                },
                next=("approval",),
            )

        def invoke(self, command, config):
            raise AssertionError("Wrong refund checkpoint was resumed")

    monkeypatch.setattr("app.api.refunds.checkpointer", lambda tenant_id: nullcontext(object()))
    monkeypatch.setattr("app.api.refunds.build_graph", lambda saver: FakeGraph())

    response = client.post(
        f"/refunds/{refund_id}/decision",
        headers=agent,
        json={"approved": True},
    )

    assert response.status_code == 403
def test_chat_reuses_history_within_same_conversation(people, monkeypatch):
    customer, _ = people
    received_history = []

    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="other", order_number="", reason=""),
    )

    def fake_rewrite(question, history):
        received_history.append((question, history))
        return question

    monkeypatch.setattr(
        "app.agent.graph.rewrite_question",
        fake_rewrite,
    )

    first = client.post("/chat", headers=customer, json={"message": "Hello there"})
    assert first.status_code == 200, first.text
    conversation_id = first.json()["conversation_id"]

    second = client.post(
        "/chat",
        headers=customer,
        json={
            "message": "Tell me more about that",
            "conversation_id": conversation_id,
        },
    )
    assert second.status_code == 200, second.text

    assert len(received_history) == 2
    assert received_history[0] == ("Hello there", [])
    assert received_history[1][0] == "Tell me more about that"
    assert received_history[1][1][0] == {
        "role": "user",
        "content": "Hello there",
    }
    assert received_history[1][1][1]["role"] == "assistant"
def test_new_conversation_does_not_receive_previous_history(people, monkeypatch):
    customer, _ = people
    received_history = []

    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="other", order_number="", reason=""),
    )

    def fake_rewrite(question, history):
        received_history.append(history)
        return question

    monkeypatch.setattr(
        "app.agent.graph.rewrite_question",
        fake_rewrite,
    )

    first = client.post("/chat", headers=customer, json={"message": "First conversation"})
    assert first.status_code == 200, first.text

    second = client.post("/chat", headers=customer, json={"message": "New conversation"})
    assert second.status_code == 200, second.text

    assert received_history == [[], []]
    assert first.json()["conversation_id"] != second.json()["conversation_id"]
