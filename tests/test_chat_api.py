from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.agent.graph import Route
from app.core.security import create_token
from app.db.models import Customer, Conversation, Message, Order, User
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
    lead_id = uuid4()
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
        s.add(
            User(
                id=lead_id,
                tenant_id=support_data.tenant_id,
                email="lead@test.com",
                password_hash="x",
                role="support_lead",
            )
        )
    support_data.lead_id = lead_id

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
                role="customer", customer_type="retail",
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


def test_chat_case_creation_returns_case_id(people, monkeypatch):
    customer, _ = people

    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="case", case_subject="Damaged item",
                        case_description="The item arrived broken."),
    )

    reply = client.post("/chat", headers=customer, json={"message": "I want to open a case"})
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["case_id"] is not None
    assert body["status"] == "done"

    from app.db.models import SupportCase
    with Session(owner) as s:
        case = s.get(SupportCase, body["case_id"])
        assert case is not None
        assert case.subject == "Damaged item"


def test_chat_case_missing_fields_asks_customer(people, monkeypatch):
    customer, _ = people

    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="case", case_subject="", case_description=""),
    )

    reply = client.post("/chat", headers=customer, json={"message": "Open a case"})
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["case_id"] is None
    assert "provide" in body["answer"].lower()


def test_chat_case_with_linked_order(people, monkeypatch):
    customer, _ = people

    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="case", case_subject="Late delivery",
                        case_description="Parcel is late.",
                        order_number="TEST-1001"),
    )

    reply = client.post("/chat", headers=customer, json={"message": "Open a case about my order"})
    assert reply.status_code == 200, reply.text
    body = reply.json()
    assert body["case_id"] is not None

    from app.db.models import SupportCase
    with Session(owner) as s:
        case = s.get(SupportCase, body["case_id"])
        assert case is not None
        assert case.order_id is not None


def test_chat_other_message_mentions_tracking_and_cases(people, monkeypatch):
    customer, _ = people

    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="other"),
    )

    reply = client.post("/chat", headers=customer, json={"message": "Hello there"})
    assert reply.status_code == 200, reply.text
    answer = reply.json()["answer"].lower()
    assert "tracking" in answer
    assert "case" in answer


def _router(sequence):
    calls = iter(sequence)

    def classify(question):
        return next(calls)

    return classify


def test_multi_turn_case_collection_creates_linked_case(people, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        _router([
            Route(intent="case", case_subject="Damaged item",
                  case_description="Box crushed"),
            Route(intent="case", order_number="TEST-1001"),
        ]),
    )
    monkeypatch.setattr("app.agent.graph.rewrite_question", lambda q, h: q)

    first = client.post("/chat", headers=customer, json={
        "message": "Open a case for my order",
    })
    assert first.status_code == 200, first.text
    body1 = first.json()
    assert body1["case_id"] is None
    assert "order number" in body1["answer"].lower()
    conversation_id = body1["conversation_id"]

    second = client.post("/chat", headers=customer, json={
        "message": "TEST-1001",
        "conversation_id": conversation_id,
    })
    assert second.status_code == 200, second.text
    body2 = second.json()
    assert body2["case_id"] is not None

    from app.db.models import SupportCase
    with Session(owner) as s:
        case = s.get(SupportCase, body2["case_id"])
        assert case is not None
        assert case.order_id is not None
        assert case.subject == "Damaged item"


def test_multi_turn_case_state_cleared_after_creation(people, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        _router([
            Route(intent="case", case_subject="Damaged",
                  case_description="Broken"),
            Route(intent="case", order_number="TEST-1001"),
        ]),
    )
    monkeypatch.setattr("app.agent.graph.rewrite_question", lambda q, h: q)

    first = client.post("/chat", headers=customer, json={
        "message": "Open a case for my order",
    })
    conversation_id = first.json()["conversation_id"]
    second = client.post("/chat", headers=customer, json={
        "message": "TEST-1001",
        "conversation_id": conversation_id,
    })
    assert second.json()["case_id"] is not None

    with Session(owner) as s:
        tenant_id = s.get(Conversation, conversation_id).tenant_id
        state_rows = s.scalars(
            select(Message).where(
                Message.tenant_id == tenant_id,
                Message.conversation_id == conversation_id,
                Message.role == "state",
            )
        ).all()
    assert state_rows == []


def test_history_excludes_state_messages(people, monkeypatch):
    customer, _ = people
    received_history = []

    monkeypatch.setattr(
        "app.api.chat.classify",
        _router([
            Route(intent="case", case_subject="Damaged",
                  case_description="Broken"),
            Route(intent="case", order_number="TEST-1001"),
        ]),
    )

    def fake_rewrite(question, history):
        received_history.append(history)
        return question

    monkeypatch.setattr("app.agent.graph.rewrite_question", fake_rewrite)

    first = client.post("/chat", headers=customer, json={
        "message": "Open a case for my order",
    })
    conversation_id = first.json()["conversation_id"]
    client.post("/chat", headers=customer, json={
        "message": "TEST-1001",
        "conversation_id": conversation_id,
    })

    assert received_history
    for history in received_history:
        assert all(m["role"] != "state" for m in history)


def test_other_customer_cannot_continue_someone_elses_conversation(people, support_data, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="case", case_subject="Damaged",
                        case_description="Broken"),
    )

    first = client.post("/chat", headers=customer, json={
        "message": "Open a case",
    })
    conversation_id = first.json()["conversation_id"]

    other_id = uuid4()
    other_customer_id = uuid4()
    with Session(owner) as s, s.begin():
        s.add(Customer(
            id=other_customer_id,
            tenant_id=support_data.tenant_id,
            customer_number=f"TEST-{other_customer_id.hex}",
            customer_type="retail",
        ))
        s.flush()
        s.add(User(
            id=other_id,
            tenant_id=support_data.tenant_id,
            email=f"intruder-{other_id.hex}@test.com",
            password_hash="x",
            role="customer",
            customer_type="retail",
            customer_id=other_customer_id,
        ))
    try:
        other = {"Authorization": f"Bearer {create_token(str(other_id), str(support_data.tenant_id))}"}

        response = client.post("/chat", headers=other, json={
            "message": "TEST-1001",
            "conversation_id": conversation_id,
        })
        assert response.status_code == 404
    finally:
        with owner.begin() as conn:
            conn.execute(delete(User).where(User.id == other_id))
            conn.execute(delete(Customer).where(Customer.id == other_customer_id))



def test_linked_customer_account_can_continue_conversation(
    people, support_data, monkeypatch
):
    customer, _ = people

    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="other"),
    )
    monkeypatch.setattr(
        "app.agent.graph.rewrite_question",
        lambda question, history: question,
    )

    first = client.post(
        "/chat",
        headers=customer,
        json={"message": "Hello from my first account"},
    )
    assert first.status_code == 200, first.text
    conversation_id = first.json()["conversation_id"]

    linked_user_id = uuid4()
    with Session(owner) as s, s.begin():
        s.add(User(
            id=linked_user_id,
            tenant_id=support_data.tenant_id,
            email=f"linked-chat-{linked_user_id.hex}@test.com",
            password_hash="x",
            role="customer",
            customer_type="retail",
            customer_id=support_data.customer_id,
        ))

    linked_headers = {
        "Authorization": (
            f"Bearer {create_token(str(linked_user_id), str(support_data.tenant_id))}"
        )
    }

    try:
        second = client.post(
            "/chat",
            headers=linked_headers,
            json={
                "message": "Continue my previous conversation",
                "conversation_id": conversation_id,
            },
        )
        assert second.status_code == 200, second.text
        assert second.json()["conversation_id"] == conversation_id
    finally:
        with owner.begin() as conn:
            conn.execute(delete(User).where(User.id == linked_user_id))

def test_duplicate_case_message_returns_existing_case(people, support_data, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        lambda q: Route(intent="case", case_subject="Damaged",
                        case_description="Broken", order_number="TEST-1001"),
    )
    monkeypatch.setattr("app.agent.graph.rewrite_question", lambda q, h: q)

    first = client.post("/chat", headers=customer, json={
        "message": "Open a case for TEST-1001",
    })
    assert first.json()["case_id"] is not None

    second = client.post("/chat", headers=customer, json={
        "message": "Open a case for TEST-1001 again",
        "conversation_id": first.json()["conversation_id"],
    })
    assert second.status_code == 200, second.text
    assert second.json()["case_id"] == first.json()["case_id"]

    from app.db.models import SupportCase
    with Session(owner) as s:
        rows = s.scalars(select(SupportCase).where(
            SupportCase.tenant_id == support_data.tenant_id,
            SupportCase.subject == "Damaged")).all()
        assert len(rows) == 1


def test_multi_turn_order_lookup_after_asking(people, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        _router([
            Route(intent="order"),
            Route(intent="order", order_number="TEST-1001"),
        ]),
    )
    monkeypatch.setattr("app.agent.graph.rewrite_question", lambda q, h: q)

    first = client.post("/chat", headers=customer, json={
        "message": "Where is my order?",
    })
    assert first.status_code == 200, first.text
    body1 = first.json()
    assert "order number" in body1["answer"].lower()
    conversation_id = body1["conversation_id"]

    second = client.post("/chat", headers=customer, json={
        "message": "TEST-1001",
        "conversation_id": conversation_id,
    })
    assert second.status_code == 200, second.text
    answer = second.json()["answer"]
    assert "TEST-1001" in answer
    assert "delivered" in answer.lower() or "shipped" in answer.lower()


def test_multi_turn_tracking_after_asking(people, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        _router([
            Route(intent="tracking"),
            Route(intent="tracking", tracking_number="TEST-TRK-1001"),
        ]),
    )
    monkeypatch.setattr("app.agent.graph.rewrite_question", lambda q, h: q)

    first = client.post("/chat", headers=customer, json={
        "message": "Track my shipment",
    })
    assert "tracking number" in first.json()["answer"].lower()
    conversation_id = first.json()["conversation_id"]

    second = client.post("/chat", headers=customer, json={
        "message": "TEST-TRK-1001",
        "conversation_id": conversation_id,
    })
    answer = second.json()["answer"]
    assert "TEST-TRK-1001" in answer
    assert "in_transit" in answer


def test_multi_turn_refund_after_asking_reason(people, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        _router([
            Route(intent="refund", order_number="TEST-1001"),
            Route(intent="refund", order_number="TEST-1001", reason="Damaged"),
        ]),
    )
    monkeypatch.setattr("app.agent.graph.rewrite_question", lambda q, h: q)

    first = client.post("/chat", headers=customer, json={
        "message": "I want a refund for TEST-1001",
    })
    assert first.status_code == 200, first.text
    assert "reason" in first.json()["answer"].lower()
    conversation_id = first.json()["conversation_id"]

    second = client.post("/chat", headers=customer, json={
        "message": "Damaged",
        "conversation_id": conversation_id,
    })
    assert second.status_code == 200, second.text
    assert second.json()["status"] == "pending_approval"
    assert second.json()["refund_id"]


def test_three_turn_case_subject_description_order(people, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        _router([
            Route(intent="case", case_subject="Damaged item"),
            Route(intent="case", case_description="The box arrived broken"),
            Route(intent="case", order_number="TEST-1001"),
        ]),
    )
    monkeypatch.setattr("app.agent.graph.rewrite_question", lambda q, h: q)

    t1 = client.post("/chat", headers=customer, json={"message": "Open a case"})
    assert t1.status_code == 200, t1.text
    assert t1.json()["case_id"] is None
    assert "description" in t1.json()["answer"].lower()
    cid = t1.json()["conversation_id"]

    t2 = client.post("/chat", headers=customer, json={
        "message": "The box arrived broken, it is about my order",
        "conversation_id": cid})
    assert t2.status_code == 200, t2.text
    assert t2.json()["case_id"] is None
    assert "order number" in t2.json()["answer"].lower()

    t3 = client.post("/chat", headers=customer, json={
        "message": "TEST-1001", "conversation_id": cid})
    assert t3.status_code == 200, t3.text
    body = t3.json()
    assert body["case_id"] is not None
    from app.db.models import SupportCase
    with Session(owner) as s:
        case = s.get(SupportCase, body["case_id"])
        assert case is not None
        assert case.subject == "Damaged item"
        assert case.order_id is not None


def test_cancel_clears_pending_state(people, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        _router([
            Route(intent="case", case_subject="Damaged"),
            Route(intent="other"),
        ]),
    )

    first = client.post("/chat", headers=customer, json={
        "message": "Open a case",
    })
    assert first.json()["case_id"] is None
    conversation_id = first.json()["conversation_id"]

    cancel = client.post("/chat", headers=customer, json={
        "message": "never mind",
        "conversation_id": conversation_id,
    })
    assert cancel.status_code == 200, cancel.text
    assert "cancelled" in cancel.json()["answer"].lower()

    with Session(owner) as s:
        tenant_id = s.get(Conversation, conversation_id).tenant_id
        state_rows = s.scalars(
            select(Message).where(
                Message.tenant_id == tenant_id,
                Message.conversation_id == conversation_id,
                Message.role == "state",
            )
        ).all()
    assert state_rows == []


def test_expired_pending_state_is_ignored(people, monkeypatch):
    customer, _ = people
    monkeypatch.setattr(
        "app.api.chat.classify",
        _router([
            Route(intent="case", case_subject="Damaged"),
            Route(intent="case", order_number="TEST-1001"),
        ]),
    )
    monkeypatch.setattr("app.agent.graph.rewrite_question", lambda q, h: q)

    first = client.post("/chat", headers=customer, json={
        "message": "Open a case for my order",
    })
    conversation_id = first.json()["conversation_id"]

    with Session(owner) as s, s.begin():
        tenant_id = s.get(Conversation, conversation_id).tenant_id
        rows = s.scalars(
            select(Message).where(
                Message.tenant_id == tenant_id,
                Message.conversation_id == conversation_id,
                Message.role == "state",
            )
        ).all()
        for row in rows:
            import json as _json
            data = _json.loads(row.content)
            data["updated_at"] = 0
            row.content = _json.dumps(data)

    second = client.post("/chat", headers=customer, json={
        "message": "TEST-1001",
        "conversation_id": conversation_id,
    })
    assert second.status_code == 200, second.text
    assert second.json()["case_id"] is None
