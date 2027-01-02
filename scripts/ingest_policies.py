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

policies_dir = Path("data/policies")
files = sorted(policies_dir.glob("*.md"))

if not files:
    raise SystemExit(f"No policy files found in {policies_dir}")

for path in files:
    response = client.post(
        "/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={"file": (path.name, path.read_bytes(), "text/markdown")},
    )
    status = response.status_code
    body = response.json() if status < 500 else response.text
    print(f"{path.name}: {status} {body}")
