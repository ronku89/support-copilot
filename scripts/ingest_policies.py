from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import settings
from app.main import app

client = TestClient(app)

if not settings.seed_password:
    raise SystemExit("SEED_PASSWORD missing in .env")

documents = [
    ("acme", Path("data/acme_refund_policy.md")),
    ("globex", Path("data/globex_refund_policy.md")),
]

for company, path in documents:
    login = client.post(
        "/auth/login",
        json={
            "company": company,
            "email": f"admin@{company}.com",
            "password": settings.seed_password,
        },
    )

    if login.status_code != 200:
        print(company, "LOGIN FAILED:", login.status_code, login.text)
        continue

    token = login.json()["access_token"]

    response = client.post(
        "/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": (
                path.name,
                path.read_bytes(),
                "text/markdown",
            )
        },
    )

    print(company, response.status_code, response.json())
