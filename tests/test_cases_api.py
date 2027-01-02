from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def login(data, email):
    response = client.post("/auth/login", json={
        "company": data.tenant_slug, "email": email, "password": data.password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_case_flow(api_data):
    customer = login(api_data, api_data.customer_email)
    linked_customer = login(api_data, api_data.linked_customer_email)
    other_customer = login(api_data, api_data.other_customer_email)
    agent = login(api_data, api_data.agent_email)
    lead = login(api_data, api_data.lead_email)

    created = client.post("/cases", headers=customer, json={
        "subject": "Damaged item", "description": "Call me on 9876543210",
        "order_id": str(api_data.order_id)})
    assert created.status_code == 201, created.text
    assert "9876543210" not in created.json()["description"]
    case_id = created.json()["id"]

    workspace = client.get(f"/support/cases/{case_id}", headers=agent)
    assert workspace.status_code == 200, workspace.text

    data = workspace.json()
    assert data["id"] == case_id
    assert data["customer"]["id"] == str(api_data.customer_id)
    assert data["order"]["id"] == str(api_data.order_id)
    assert data["order"]["order_number"].endswith("-1001")
    assert data["messages"] == []

    public_message = client.post(
        f"/support/cases/{case_id}/messages",
        headers=agent,
        json={
            "body": "Please call me on 9876543210",
            "is_internal": False,
        },
    )
    assert public_message.status_code == 201, public_message.text
    public_data = public_message.json()
    assert public_data["sender_id"] == str(api_data.agent_id)
    assert public_data["sender_role"] == "support_agent"
    assert public_data["is_internal"] is False
    assert "9876543210" not in public_data["body"]

    internal_message = client.post(
        f"/support/cases/{case_id}/messages",
        headers=agent,
        json={
            "body": "Internal review required.",
            "is_internal": True,
        },
    )
    assert internal_message.status_code == 201, internal_message.text
    assert internal_message.json()["is_internal"] is True

    messages = client.get(
        f"/support/cases/{case_id}/messages",
        headers=agent,
    )
    assert messages.status_code == 200, messages.text
    assert len(messages.json()) == 2
    assert messages.json()[1]["body"] == "Internal review required."

    lead_cases = client.get("/support/cases", headers=lead)
    assert lead_cases.status_code == 200, lead_cases.text
    assert any(item["id"] == case_id for item in lead_cases.json())

    lead_workspace = client.get(
        f"/support/cases/{case_id}", headers=lead
    )
    assert lead_workspace.status_code == 200, lead_workspace.text

    lead_message = client.post(
        f"/support/cases/{case_id}/messages",
        headers=lead,
        json={"body": "Lead review completed.", "is_internal": True},
    )
    assert lead_message.status_code == 201, lead_message.text
    assert lead_message.json()["sender_role"] == "support_lead"
    assert lead_message.json()["is_internal"] is True

    lead_messages = client.get(
        f"/support/cases/{case_id}/messages", headers=lead
    )
    assert lead_messages.status_code == 200, lead_messages.text
    assert len(lead_messages.json()) == 3
    assert lead_messages.json()[-1]["body"] == "Lead review completed."
    assert lead_messages.json()[-1]["is_internal"] is True

    customer_messages = client.get(
        f"/cases/{case_id}/messages", headers=customer
    )
    assert customer_messages.status_code == 200, customer_messages.text
    assert len(customer_messages.json()) == 1
    assert customer_messages.json()[0]["body"].startswith("Please call me")
    assert all(not item["is_internal"] for item in customer_messages.json())
    assert all(
        item["body"] not in (
            "Internal review required.",
            "Lead review completed.",
        )
        for item in customer_messages.json()
    )

    rejected_internal = client.post(
        f"/cases/{case_id}/messages",
        headers=customer,
        json={"body": "Trying to create an internal note.", "is_internal": True},
    )
    assert rejected_internal.status_code == 422, rejected_internal.text

    customer_reply = client.post(
        f"/cases/{case_id}/messages",
        headers=customer,
        json={"body": "Customer reply; call me on 9876543210."},
    )
    assert customer_reply.status_code == 201, customer_reply.text
    assert customer_reply.json()["sender_id"] == str(api_data.customer_user_id)
    assert customer_reply.json()["sender_role"] == "customer"
    assert customer_reply.json()["is_internal"] is False
    assert "9876543210" not in customer_reply.json()["body"]

    linked_messages = client.get(
        f"/cases/{case_id}/messages", headers=linked_customer
    )
    assert linked_messages.status_code == 200, linked_messages.text
    assert len(linked_messages.json()) == 2
    assert linked_messages.json()[-1]["sender_role"] == "customer"

    linked_reply = client.post(
        f"/cases/{case_id}/messages",
        headers=linked_customer,
        json={"body": "Reply from linked login."},
    )
    assert linked_reply.status_code == 201, linked_reply.text
    assert linked_reply.json()["sender_id"] == str(api_data.linked_customer_user_id)
    assert linked_reply.json()["is_internal"] is False

    assert client.get(
        f"/cases/{case_id}/messages", headers=other_customer
    ).status_code == 404
    assert client.post(
        f"/cases/{case_id}/messages",
        headers=other_customer,
        json={"body": "Should not access this case."},
    ).status_code == 404

    staff_messages_after_replies = client.get(
        f"/support/cases/{case_id}/messages", headers=agent
    )
    assert staff_messages_after_replies.status_code == 200
    assert len(staff_messages_after_replies.json()) == 5
    assert staff_messages_after_replies.json()[-1]["body"] == "Reply from linked login."

    assert client.get(
        f"/support/cases/{case_id}/messages",
        headers=customer,
    ).status_code == 403

    customer_case = client.get(f"/cases/{case_id}", headers=customer)
    assert customer_case.status_code == 200
    assert "messages" not in customer_case.json()
    assert data["shipments"] == []

    assert client.get(
        f"/support/cases/{case_id}", headers=customer
    ).status_code == 403

    assert client.get(
        "/support/cases/00000000-0000-0000-0000-000000000000",
        headers=agent,
    ).status_code == 404

    assert client.get(f"/cases/{case_id}", headers=customer).status_code == 200
    assert client.get("/support/cases", headers=customer).status_code == 403
    assert client.patch(f"/support/cases/{case_id}", headers=customer,
                        json={"status": "closed"}).status_code == 403

    updated = client.patch(
        f"/support/cases/{case_id}",
        headers=agent,
        json={"status": "in_progress"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["assigned_to"] is None

    agent_assignment = client.patch(
        f"/support/cases/{case_id}",
        headers=agent,
        json={"assigned_to": str(api_data.agent_id)},
    )
    assert agent_assignment.status_code == 403, agent_assignment.text

    agent_unassignment = client.patch(
        f"/support/cases/{case_id}",
        headers=agent,
        json={"assigned_to": None},
    )
    assert agent_unassignment.status_code == 403, agent_unassignment.text

    kept = client.patch(
        f"/support/cases/{case_id}",
        headers=agent,
        json={"priority": "high"},
    )
    assert kept.status_code == 200, kept.text
    assert kept.json()["priority"] == "high"
    assert kept.json()["assigned_to"] is None

    lead_updated = client.patch(
        f"/support/cases/{case_id}",
        headers=lead,
        json={"priority": "urgent", "status": "in_progress"},
    )
    assert lead_updated.status_code == 200, lead_updated.text
    assert lead_updated.json()["priority"] == "urgent"

    lead_assignment = client.patch(
        f"/support/cases/{case_id}",
        headers=lead,
        json={"assigned_to": str(api_data.agent_id)},
    )
    assert lead_assignment.status_code == 200, lead_assignment.text
    assert lead_assignment.json()["assigned_to"] == str(api_data.agent_id)

    lead_bad_assignment = client.patch(
        f"/support/cases/{case_id}",
        headers=lead,
        json={"assigned_to": str(api_data.customer_user_id)},
    )
    assert lead_bad_assignment.status_code == 400

    lead_unassignment = client.patch(
        f"/support/cases/{case_id}",
        headers=lead,
        json={"assigned_to": None},
    )
    assert lead_unassignment.status_code == 200, lead_unassignment.text
    assert lead_unassignment.json()["assigned_to"] is None
