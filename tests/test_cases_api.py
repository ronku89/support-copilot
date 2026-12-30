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
    agent = login(api_data, api_data.agent_email)

    created = client.post("/cases", headers=customer, json={
        "subject": "Damaged item", "description": "Call me on 9876543210",
        "order_id": str(api_data.order_id)})
    assert created.status_code == 201, created.text
    assert "9876543210" not in created.json()["description"]
    case_id = created.json()["id"]

    assert client.get(f"/cases/{case_id}", headers=customer).status_code == 200
    assert client.get("/support/cases", headers=customer).status_code == 403
    assert client.patch(f"/support/cases/{case_id}", headers=customer,
                        json={"status": "closed"}).status_code == 403

    updated = client.patch(f"/support/cases/{case_id}", headers=agent, json={
        "status": "in_progress", "assigned_to": str(api_data.agent_id)})
    assert updated.status_code == 200, updated.text
    assert updated.json()["assigned_to"] == str(api_data.agent_id)

    kept = client.patch(f"/support/cases/{case_id}", headers=agent,
                        json={"priority": "high"})
    assert kept.json()["assigned_to"] == str(api_data.agent_id)

    bad = client.patch(f"/support/cases/{case_id}", headers=agent,
                       json={"assigned_to": str(api_data.customer_id)})
    assert bad.status_code == 400
