from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

client = TestClient(app)

if not settings.seed_password:
    raise SystemExit("SEED_PASSWORD missing in .env")

login = client.post(
    "/auth/login",
    json={
        "company": "asteron",
        "email": "admin@asteron.com",
        "password": settings.seed_password,
    },
)

if login.status_code != 200:
    raise SystemExit(f"LOGIN FAILED: {login.status_code} {login.text}")

token = login.json()["access_token"]

path = Path("data/asteron_refund_policy.md")
response = client.post(
    "/documents",
    headers={"Authorization": f"Bearer {token}"},
    files={"file": (path.name, path.read_bytes(), "text/markdown")},
)
print("asteron", response.status_code, response.json())
