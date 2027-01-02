import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.core.config import settings
from sqlalchemy import select
from app.db.models import User
from app.db.session import tenant_session

client = TestClient(app)

PASSWORD = settings.seed_password


def login(company, email, password=PASSWORD):
    return client.post(
        "/auth/login",
        json={
            "company": company,
            "email": email,
            "password": password,
        },
    )


def test_admin_login_success():
    response = login("asteron", "admin@asteron.com")

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["access_token"]


def test_invalid_password():
    response = login("asteron", "admin@asteron.com", "wrong-password")

    assert response.status_code == 401


def test_invalid_company():
    response = login("unknown", "admin@asteron.com")

    assert response.status_code == 401


def test_me_with_valid_token():
    token = login("asteron", "admin@asteron.com").json()["access_token"]

    response = client.get(
        "/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 200
    assert response.json()["email"] == "admin@asteron.com"
    assert response.json()["role"] == "admin"


def test_me_without_token():
    response = client.get("/me")

    assert response.status_code == 401


def test_me_with_invalid_token():
    response = client.get(
        "/me",
        headers={"Authorization": "Bearer invalid-token"},
    )

    assert response.status_code == 401

def test_login_rate_limit_uses_client_ip(monkeypatch):
    captured = []

    monkeypatch.setattr(
        "app.api.auth.check_login_limits",
        lambda ip, company, email: captured.append((ip, company, email)),
    )

    response = login("unknown", "admin@asteron.com", "wrong-password")

    assert response.status_code == 401
    assert captured == [("testclient", "unknown", "admin@asteron.com")]



def test_token_with_wrong_issuer_rejected():
    import jwt
    from app.core.security import read_token
    from app.core.config import settings

    token = jwt.encode(
        {"sub": "u", "tid": "t", "exp": 9999999999,
         "iss": "wrong-issuer", "aud": "support-copilot-api"},
        settings.jwt_secret, algorithm="HS256",
    )
    with pytest.raises(jwt.InvalidTokenError):
        read_token(token)


def test_token_with_wrong_audience_rejected():
    import jwt
    from app.core.security import read_token
    from app.core.config import settings

    token = jwt.encode(
        {"sub": "u", "tid": "t", "exp": 9999999999,
         "iss": "support-copilot", "aud": "wrong-audience"},
        settings.jwt_secret, algorithm="HS256",
    )
    with pytest.raises(jwt.InvalidTokenError):
        read_token(token)


def test_token_missing_issuer_or_audience_rejected():
    import jwt
    from app.core.security import read_token
    from app.core.config import settings

    token = jwt.encode(
        {"sub": "u", "tid": "t", "exp": 9999999999},
        settings.jwt_secret, algorithm="HS256",
    )
    with pytest.raises(jwt.InvalidTokenError):
        read_token(token)

def test_inactive_user_cannot_login(api_data):
    with tenant_session(api_data.tenant_id) as session:
        user = session.scalar(
            select(User).where(User.email == api_data.customer_email)
        )
        user.is_active = False

    response = login(
        api_data.tenant_slug,
        api_data.customer_email,
        api_data.password,
    )

    assert response.status_code == 401


def test_existing_token_rejected_after_account_disabled(api_data):
    token_response = login(
        api_data.tenant_slug,
        api_data.customer_email,
        api_data.password,
    )
    assert token_response.status_code == 200
    token = token_response.json()["access_token"]

    with tenant_session(api_data.tenant_id) as session:
        user = session.scalar(
            select(User).where(User.email == api_data.customer_email)
        )
        user.is_active = False

    response = client.get(
        "/me",
        headers={"Authorization": f"Bearer {token}"},
    )

    assert response.status_code == 401
