from fastapi.testclient import TestClient
from redis.exceptions import RedisError
from sqlalchemy.exc import OperationalError

from app.api import health
from app.main import app

client = TestClient(app)


def fail(error):
    def raise_error(*args, **kwargs):
        raise error
    return raise_error


def test_ready_when_services_are_up():
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_database_down_returns_503(monkeypatch):
    monkeypatch.setattr(health, "SessionLocal", fail(OperationalError("x", {}, Exception())))
    response = client.get("/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "unavailable"


def test_redis_down_is_degraded(monkeypatch):
    monkeypatch.setattr(health.client, "ping", fail(RedisError()))
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"



def test_ready_does_not_expose_component_details():
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)
    r = client.get("/ready")
    body = r.json()
    assert body["status"] in {"ready", "degraded", "unavailable"}
    # Individual component statuses must not be exposed publicly.
    assert "database" not in body
    assert "redis" not in body
