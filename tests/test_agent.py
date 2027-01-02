from uuid import uuid4

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command
from sqlalchemy.orm import Session

from app.agent.graph import Route, build_graph
from app.db.models import RefundRequest, User
from app.agent.decisions import apply_decision
from test_support_tools import owner
from app.agent import graph as graph_module


def fake_router(question):
    return Route(intent="refund", order_number="TEST-1003", reason="Damaged")


def start_refund(user):
    graph = build_graph(InMemorySaver(), router=fake_router)
    config = {"configurable": {"thread_id": str(uuid4())}}
    result = graph.invoke({"question": "refund", "user_id": str(user.id),
                           "customer_id": str(user.customer_id) if user.customer_id else None,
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


def test_reviewer_cannot_approve_own_refund(support_data):
    agent_id = uuid4()
    refund_id = uuid4()

    with Session(owner) as s, s.begin():
        s.add(User(
            id=agent_id,
            tenant_id=support_data.tenant_id,
            email="requester-agent@test.com",
            password_hash="x",
            role="support_agent",
        ))
        s.flush()

        s.add(RefundRequest(
            id=refund_id,
            tenant_id=support_data.tenant_id,
            order_id=support_data.order_id,
            requested_by=agent_id,
            amount=100,
            reason="Damaged",
            status="pending",
        ))

    with pytest.raises(PermissionError, match="own refund"):
        apply_decision(
            support_data.tenant_id,
            refund_id,
            agent_id,
            True,
        )

    assert status_of(refund_id) == "pending"

def test_missing_refund_returns_lookup_error(support_data):
    agent_id = uuid4()
    with Session(owner) as s, s.begin():
        s.add(User(
            id=agent_id,
            tenant_id=support_data.tenant_id,
            email="missing-refund-agent@test.com",
            password_hash="x",
            role="support_agent",
        ))

    with pytest.raises(LookupError, match="not found"):
        apply_decision(
            support_data.tenant_id,
            uuid4(),
            agent_id,
            True,
        )


def test_graph_routes_using_rewritten_question(monkeypatch):
    received = []

    def fake_rewrite(question, history):
        assert question == "What about this?"
        assert history == [{"role": "user", "content": "Where is order TEST-1003?"}]
        return "What is the status of order TEST-1003?"

    def capture_router(question):
        received.append(question)
        return Route(intent="other", order_number="", reason="")

    monkeypatch.setattr(graph_module, "rewrite_question", fake_rewrite)

    graph = build_graph(InMemorySaver(), router=capture_router)
    graph.invoke(
        {
            "question": "What about this?",
            "history": [{"role": "user", "content": "Where is order TEST-1003?"}],
        },
        {"configurable": {"thread_id": str(uuid4())}},
    )

    assert received == ["What is the status of order TEST-1003?"]


@pytest.mark.parametrize("tracking_number", [None, "", "   "])
def test_tracking_node_empty_tracking_asks_customer(monkeypatch, tracking_number):
    called = []

    def spy_call_tool(state, name, args):
        called.append((name, args))
        return {"found": True}

    monkeypatch.setattr(graph_module, "call_tool", spy_call_tool)

    result = graph_module.tracking_node({
        "tracking_number": tracking_number,
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    })

    assert called == []
    assert result["answer"] == (
        "Please provide your tracking number so I can look up the shipment."
    )


def test_case_node_creates_case(monkeypatch):
    def spy_call_tool(state, name, args):
        assert name == "create_support_case"
        assert args["subject"] == "Damaged item"
        assert args["description"] == "Arrived broken"
        return {
            "created": True,
            "case_id": "case-123",
            "case_number": "CASE-ABC123",
            "status": "open",
            "message": "Support case CASE-ABC123 created.",
        }

    monkeypatch.setattr(graph_module, "call_tool", spy_call_tool)

    result = graph_module.case_node({
        "case_subject": "Damaged item",
        "case_description": "Arrived broken",
        "order_number": "",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    })

    assert result["case_id"] == "case-123"
    assert "CASE-ABC123" in result["answer"]


@pytest.mark.parametrize("case_subject,case_description,expected", [
    ("", "desc", "subject"),
    ("subj", "", "description"),
    ("", "", "subject"),
    ("   ", "   ", "subject"),
])
def test_case_node_missing_fields_asks_customer(monkeypatch, case_subject, case_description, expected):
    called = []

    def spy_call_tool(state, name, args):
        called.append(name)
        return {"created": True}

    monkeypatch.setattr(graph_module, "call_tool", spy_call_tool)

    result = graph_module.case_node({
        "case_subject": case_subject,
        "case_description": case_description,
        "order_number": "",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    })

    assert called == []
    assert expected in result["answer"].lower()
    assert "case_id" not in result


def test_case_node_order_not_found_returns_message(monkeypatch):
    def spy_call_tool(state, name, args):
        return {"created": False, "message": "The selected order was not found."}

    monkeypatch.setattr(graph_module, "call_tool", spy_call_tool)

    result = graph_module.case_node({
        "case_subject": "Late delivery",
        "case_description": "Parcel is late",
        "order_number": "NO-SUCH-ORDER",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    })

    assert result["answer"] == "The selected order was not found."
    assert "case_id" not in result


def _route_state(prior=None):
    return {
        "question": "What about this?",
        "history": [],
        "prior": prior or {},
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    }


def test_route_node_pending_override_keeps_case_intent(monkeypatch):
    monkeypatch.setattr(graph_module, "rewrite_question", lambda q, h: q)

    def other_router(question):
        return Route(intent="other")

    recorded = []

    def recording_case_node(state):
        recorded.append(state)
        return {"answer": "ok"}

    monkeypatch.setattr(graph_module, "case_node", recording_case_node)
    graph = build_graph(InMemorySaver(), router=other_router)
    graph.invoke(_route_state(prior={
        "pending_intent": "case",
        "case_subject": "Damaged",
        "case_description": "Broken",
    }), {"configurable": {"thread_id": str(uuid4())}})

    assert recorded and recorded[0]["intent"] == "case"
    assert recorded[0]["case_subject"] == "Damaged"
    assert recorded[0]["case_description"] == "Broken"


def test_case_node_asks_for_order_number_when_order_referenced(monkeypatch):
    called = []

    def spy(state, name, args):
        called.append(name)
        return {"created": True}

    monkeypatch.setattr(graph_module, "call_tool", spy)

    result = graph_module.case_node({
        "question": "please open a case for my order",
        "case_subject": "Damaged",
        "case_description": "Broken",
        "order_number": "",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    })

    assert called == []
    assert "order number" in result["answer"].lower()
    assert result["pending_state"]["pending_intent"] == "case"
    assert result["pending_state"]["case_subject"] == "Damaged"


def test_case_node_missing_fields_returns_pending_state(monkeypatch):
    monkeypatch.setattr(graph_module, "call_tool", lambda *a, **k: {"created": True})
    result = graph_module.case_node({
        "question": "open a case",
        "case_subject": "",
        "case_description": "Broken",
        "order_number": "",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    })

    assert result["pending_state"]["pending_intent"] == "case"
    assert result["pending_state"]["case_description"] == "Broken"


def test_case_node_success_clears_pending_state(monkeypatch):
    monkeypatch.setattr(
        graph_module, "call_tool",
        lambda state, name, args: {
            "created": True,
            "case_id": "case-1",
            "case_number": "CASE-1",
            "status": "open",
            "message": "Support case CASE-1 created.",
        },
    )

    result = graph_module.case_node({
        "question": "open a case",
        "case_subject": "Damaged",
        "case_description": "Broken",
        "order_number": "",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    })

    assert result["case_id"] == "case-1"
    assert result["pending_state"]["pending_intent"] is None


def test_order_node_asks_for_order_number_when_missing(monkeypatch):
    called = []
    monkeypatch.setattr(graph_module, "call_tool", lambda *a, **k: called.append(1) or {})
    result = graph_module.order_node({
        "order_number": "",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    })
    assert called == []
    assert "order number" in result["answer"].lower()
    assert result["pending_state"]["pending_intent"] == "order"


def test_tracking_node_empty_returns_pending_tracking(monkeypatch):
    monkeypatch.setattr(graph_module, "call_tool", lambda *a, **k: {"found": True})
    result = graph_module.tracking_node({
        "tracking_number": "",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    })
    assert result["pending_state"]["pending_intent"] == "tracking"


def test_refund_node_asks_for_order_number_when_missing(monkeypatch):
    called = []
    monkeypatch.setattr(graph_module, "call_tool", lambda *a, **k: called.append(1) or {})
    result = graph_module.refund_node({
        "order_number": "",
        "reason": "Damaged",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    }, {"configurable": {"thread_id": "t"}})
    assert called == []
    assert "order number" in result["answer"].lower()
    assert result["pending_state"]["pending_intent"] == "refund"


def test_refund_node_asks_for_reason_when_missing(monkeypatch):
    called = []
    monkeypatch.setattr(graph_module, "call_tool", lambda *a, **k: called.append(1) or {})
    result = graph_module.refund_node({
        "order_number": "TEST-1003",
        "reason": "",
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    }, {"configurable": {"thread_id": "t"}})
    assert called == []
    assert "reason" in result["answer"].lower()
    assert result["pending_state"]["pending_intent"] == "refund"


def test_new_intent_does_not_consume_pending_fields(monkeypatch):
    monkeypatch.setattr(graph_module, "rewrite_question", lambda q, h: q)

    def order_router(question):
        return Route(intent="order", order_number="TEST-1001")

    recorded = []

    def recording_order_node(state):
        recorded.append(state)
        return {"answer": "ok"}

    monkeypatch.setattr(graph_module, "order_node", recording_order_node)
    graph = build_graph(InMemorySaver(), router=order_router)
    graph.invoke({
        "question": "Where is my order TEST-1001?",
        "history": [],
        "prior": {
            "pending_intent": "case",
            "case_subject": "Damaged",
            "case_description": "Broken",
        },
        "user_id": str(uuid4()),
        "tenant_id": str(uuid4()),
        "role": "customer",
    }, {"configurable": {"thread_id": str(uuid4())}})

    assert recorded and recorded[0]["intent"] == "order"
    assert recorded[0]["case_subject"] == ""
    assert recorded[0]["case_description"] == ""
