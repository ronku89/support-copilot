from fastapi.testclient import TestClient
from app.core.config import settings
from app.main import app

client = TestClient(app)

if not settings.seed_password:
    raise SystemExit("SEED_PASSWORD missing")

cases = [
    {
        "company": "acme",
        "question": "How many days after delivery can customers request a refund?"
    },
    {
        "company": "globex",
        "question": "Are refunds paid as store credit?"
    }
]

for case in cases:
    company = case["company"]

    login = client.post("/auth/login", json={
        "company": company,
        "email": f"admin@{company}.com",
        "password": settings.seed_password
    })

    if login.status_code != 200:
        print(company, "LOGIN FAILED:", login.text)
        continue

    token = login.json()["access_token"]

    response = client.post(
        "/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": case["question"]}
    )

    print(f"\nCOMPANY: {company}")
    print("STATUS:", response.status_code)
    print("RESPONSE:", response.json())

