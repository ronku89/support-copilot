from uuid import uuid4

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


def test_shipments_requires_auth(api_data):
    resp = client.get(f"/orders/{api_data.order_id}/shipments")
    assert resp.status_code == 401


def test_agent_cannot_access_customer_shipments(api_data):
    token = _login(api_data, api_data.agent_email)
    resp = client.get(
        f"/orders/{api_data.order_id}/shipments", headers=_headers(token)
    )
    assert resp.status_code == 403


def test_customer_can_list_order_shipments(api_data):
    token = _login(api_data, api_data.customer_email)
    resp = client.get(
        f"/orders/{api_data.order_id}/shipments", headers=_headers(token)
    )
    assert resp.status_code == 200
    assert resp.json() == []


def test_list_shipments_missing_order_returns_404(api_data):
    token = _login(api_data, api_data.customer_email)
    resp = client.get(f"/orders/{uuid4()}/shipments", headers=_headers(token))
    assert resp.status_code == 404


def test_get_missing_shipment_returns_404(api_data):
    token = _login(api_data, api_data.customer_email)
    resp = client.get(f"/shipments/{uuid4()}", headers=_headers(token))
    assert resp.status_code == 404


def test_tracking_missing_returns_404(api_data):
    token = _login(api_data, api_data.customer_email)
    resp = client.get(
        "/shipments/track/NO-SUCH-TRACKING", headers=_headers(token)
    )
    assert resp.status_code == 404


def test_shipment_events_missing_returns_404(api_data):
    token = _login(api_data, api_data.customer_email)
    resp = client.get(
        f"/shipments/{uuid4()}/events", headers=_headers(token)
    )
    assert resp.status_code == 404
