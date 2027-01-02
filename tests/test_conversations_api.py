from datetime import datetime, timedelta, timezone
from uuid import uuid4

from fastapi.testclient import TestClient
from sqlalchemy import delete
from sqlalchemy.orm import Session

from app.core.security import create_token
from app.db.models import Customer, Conversation, Message, Tenant, User
from app.main import app
from test_support_tools import owner

client = TestClient(app)


def _headers(user):
    token = create_token(str(user.id), str(user.tenant_id))
    return {"Authorization": f"Bearer {token}"}


def _mk_conversation(tenant_id, customer_id, created_by_user_id, messages):
    base = datetime.now(timezone.utc)
    with Session(owner) as s, s.begin():
        conv = Conversation(
            tenant_id=tenant_id,
            customer_id=customer_id,
            created_by_user_id=created_by_user_id,
        )
        s.add(conv)
        s.flush()
        for i, (role, content) in enumerate(messages):
            s.add(
                Message(
                    tenant_id=tenant_id,
                    conversation_id=conv.id,
                    role=role,
                    content=content,
                    created_at=base + timedelta(seconds=i),
                )
            )
        return conv.id


def _cleanup(conversation_ids, user_ids=(), customer_ids=()):
    with owner.begin() as conn:
        conn.execute(
            delete(Message).where(Message.conversation_id.in_(conversation_ids))
        )
        conn.execute(
            delete(Conversation).where(Conversation.id.in_(conversation_ids))
        )
        if user_ids:
            conn.execute(delete(User).where(User.id.in_(list(user_ids))))
        if customer_ids:
            conn.execute(
                delete(Customer).where(Customer.id.in_(list(customer_ids)))
            )


def _create_customer_user(tenant_id, email_prefix):
    customer_id = uuid4()
    user_id = uuid4()
    with Session(owner) as s, s.begin():
        s.add(
            Customer(
                id=customer_id,
                tenant_id=tenant_id,
                customer_number=f"TEST-{customer_id.hex}",
                customer_type="retail",
            )
        )
        s.flush()
        s.add(
            User(
                id=user_id,
                tenant_id=tenant_id,
                email=f"{email_prefix}-{user_id.hex}@test.com",
                password_hash="x",
                role="customer",
                customer_type="retail",
                customer_id=customer_id,
            )
        )
    return customer_id, user_id


def test_list_conversations_scoped_and_titled(support_data):
    conv = _mk_conversation(
        support_data.tenant_id,
        support_data.customer_id,
        support_data.id,
        [
            ("user", "Where is my order TEST-1001?"),
            ("assistant", "Order TEST-1001 is shipped."),
            ("state", '{"pending_intent": "order"}'),
        ],
    )
    try:
        response = client.get("/conversations", headers=_headers(support_data))
        assert response.status_code == 200, response.text
        items = response.json()
        mine = [c for c in items if c["id"] == str(conv)]
        assert mine
        assert mine[0]["title"].startswith("Where is my order")
    finally:
        _cleanup([conv])


def test_messages_exclude_state_rows(support_data):
    conv = _mk_conversation(
        support_data.tenant_id,
        support_data.customer_id,
        support_data.id,
        [
            ("user", "Hello"),
            ("state", '{"pending_intent": "case"}'),
            ("assistant", "Hi"),
        ],
    )
    try:
        response = client.get(
            f"/conversations/{conv}/messages",
            headers=_headers(support_data),
        )
        assert response.status_code == 200, response.text
        roles = [m["role"] for m in response.json()]
        assert "state" not in roles
        assert roles == ["user", "assistant"]
    finally:
        _cleanup([conv])


def test_messages_chronological(support_data):
    conv = _mk_conversation(
        support_data.tenant_id,
        support_data.customer_id,
        support_data.id,
        [
            ("user", "First"),
            ("assistant", "Second"),
            ("user", "Third"),
        ],
    )
    try:
        response = client.get(
            f"/conversations/{conv}/messages",
            headers=_headers(support_data),
        )
        contents = [m["content"] for m in response.json()]
        assert contents == ["First", "Second", "Third"]
    finally:
        _cleanup([conv])


def test_other_customer_cannot_read_conversation(support_data):
    conv = _mk_conversation(
        support_data.tenant_id,
        support_data.customer_id,
        support_data.id,
        [("user", "Private")],
    )
    other_customer_id, other_user_id = _create_customer_user(
        support_data.tenant_id, "conv-other"
    )
    try:
        other = {
            "Authorization": (
                f"Bearer {create_token(str(other_user_id), str(support_data.tenant_id))}"
            )
        }
        response = client.get(
            f"/conversations/{conv}/messages",
            headers=other,
        )
        assert response.status_code == 404
    finally:
        _cleanup([conv], [other_user_id], [other_customer_id])


def test_linked_customer_account_can_read_shared_conversation(support_data):
    conv = _mk_conversation(
        support_data.tenant_id,
        support_data.customer_id,
        support_data.id,
        [("user", "Shared customer history")],
    )
    linked_user_id = uuid4()
    with Session(owner) as s, s.begin():
        s.add(
            User(
                id=linked_user_id,
                tenant_id=support_data.tenant_id,
                email=f"linked-{linked_user_id.hex}@test.com",
                password_hash="x",
                role="customer",
                customer_type="retail",
                customer_id=support_data.customer_id,
            )
        )
    try:
        linked_headers = {
            "Authorization": (
                f"Bearer {create_token(str(linked_user_id), str(support_data.tenant_id))}"
            )
        }

        listing = client.get("/conversations", headers=linked_headers)
        assert listing.status_code == 200, listing.text
        assert str(conv) in [item["id"] for item in listing.json()]

        messages = client.get(
            f"/conversations/{conv}/messages",
            headers=linked_headers,
        )
        assert messages.status_code == 200, messages.text
        assert messages.json()[0]["content"] == "Shared customer history"
    finally:
        _cleanup([conv], [linked_user_id])


def test_other_tenant_cannot_read_conversation(support_data):
    conv = _mk_conversation(
        support_data.tenant_id,
        support_data.customer_id,
        support_data.id,
        [("user", "Private")],
    )
    other_tenant = uuid4()
    other_user = uuid4()
    other_customer_id = uuid4()

    with Session(owner) as s, s.begin():
        s.add(
            Tenant(
                id=other_tenant,
                name="Other",
                slug=f"other-{other_tenant.hex}",
            )
        )
        s.flush()
        s.add(
            Customer(
                id=other_customer_id,
                tenant_id=other_tenant,
                customer_number=f"TEST-{other_customer_id.hex}",
                customer_type="retail",
            )
        )
        s.flush()
        s.add(
            User(
                id=other_user,
                tenant_id=other_tenant,
                email=f"tenant-other-{other_user.hex}@test.com",
                password_hash="x",
                role="customer",
                customer_type="retail",
                customer_id=other_customer_id,
            )
        )

    try:
        other = {
            "Authorization": (
                f"Bearer {create_token(str(other_user), str(other_tenant))}"
            )
        }
        response = client.get(
            f"/conversations/{conv}/messages",
            headers=other,
        )
        assert response.status_code == 404
    finally:
        _cleanup([conv])
        with owner.begin() as conn:
            conn.execute(delete(User).where(User.id == other_user))
            conn.execute(
                delete(Customer).where(Customer.id == other_customer_id)
            )
            conn.execute(delete(Tenant).where(Tenant.id == other_tenant))


def test_conversations_require_authentication():
    assert client.get("/conversations").status_code == 401
    assert client.get(f"/conversations/{uuid4()}/messages").status_code == 401


def test_conversation_listing_excludes_other_customers(support_data):
    conv = _mk_conversation(
        support_data.tenant_id,
        support_data.customer_id,
        support_data.id,
        [("user", "Mine")],
    )
    other_customer_id, other_user_id = _create_customer_user(
        support_data.tenant_id, "list-other"
    )
    try:
        other = {
            "Authorization": (
                f"Bearer {create_token(str(other_user_id), str(support_data.tenant_id))}"
            )
        }
        response = client.get("/conversations", headers=other)
        assert response.status_code == 200
        assert str(conv) not in [c["id"] for c in response.json()]
    finally:
        _cleanup([conv], [other_user_id], [other_customer_id])
