from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

client = TestClient(app)


def login(company: str) -> str:
    response = client.post("/auth/login", json={
        "company": company,
        "email": f"admin@{company}.com",
        "password": settings.seed_password,
    })
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


def test_ask_requires_authentication():
    response = client.post("/ask", json={
        "question": "What is the refund policy?"
    })
    assert response.status_code == 401


def test_acme_cannot_retrieve_globex_policy():
    token = login("acme")

    response = client.post(
        "/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "Are refunds given as store credit?"},
    )

    assert response.status_code == 200, response.text
    result = response.json()

    assert "globex_refund_policy.md" not in [
        citation["title"] for citation in result["citations"]
    ]


def test_unknown_question_returns_no_citations():
    token = login("acme")

    response = client.post(
        "/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "What is the CEO's personal phone number?"},
    )

    assert response.status_code == 200, response.text
    result = response.json()

    assert result["citations"] == []
    assert result["answer"] == "I don't know based on the company documents."

