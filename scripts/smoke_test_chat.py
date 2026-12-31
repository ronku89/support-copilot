from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

client = TestClient(app)

if not settings.seed_password:
    raise SystemExit("SEED_PASSWORD missing")

login = client.post(
    "/auth/login",
    json={
        "company": "asteron",
        "email": "admin@asteron.com",
        "password": settings.seed_password,
    },
)

if login.status_code != 200:
    raise SystemExit(f"LOGIN FAILED: {login.text}")

token = login.json()["access_token"]

response = client.post(
    "/ask",
    headers={"Authorization": f"Bearer {token}"},
    json={"question": "How many days after delivery can customers request a refund?"},
)

print("\nCOMPANY: asteron")
print("STATUS:", response.status_code)
print("RESPONSE:", response.json())
