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
    assert response.json()["database"] == "down"


def test_redis_down_is_degraded(monkeypatch):
    monkeypatch.setattr(health.client, "ping", fail(RedisError()))
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "degraded"
