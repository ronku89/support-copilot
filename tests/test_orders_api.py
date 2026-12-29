from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def _login(api_data, email):
    resp = client.post(
        "/auth/login",
        json={
            "company": api_data.tenant_slug,
            "email": email,
            "password": api_data.password,
        },
    )
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _headers(token):
    return {"Authorization": f"Bearer {token}"}


def test_list_orders_requires_auth(api_data):
    resp = client.get("/orders")
    assert resp.status_code == 401


def test_customer_can_list_orders(api_data):
    token = _login(api_data, api_data.customer_email)
    resp = client.get("/orders", headers=_headers(token))
    assert resp.status_code == 200
    data = resp.json()
    assert isinstance(data, list)
    assert any(o["order_number"].endswith("-1001") for o in data)


def test_agent_cannot_access_customer_orders(api_data):
    token = _login(api_data, api_data.agent_email)
    resp = client.get("/orders", headers=_headers(token))
    assert resp.status_code == 403


def test_customer_can_get_own_order(api_data):
    token = _login(api_data, api_data.customer_email)
    resp = client.get(f"/orders/{api_data.order_id}", headers=_headers(token))
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "shipped"
    assert "items" in body


def test_get_missing_order_returns_404(api_data):
    from uuid import uuid4

    token = _login(api_data, api_data.customer_email)
    resp = client.get(f"/orders/{uuid4()}", headers=_headers(token))
    assert resp.status_code == 404
