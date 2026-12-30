import logging

from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_response_contains_server_generated_request_id():
    response = client.get("/health", headers={"X-Request-ID": "untrusted-client-value"})

    assert response.status_code == 200
    request_id = response.headers["X-Request-ID"]
    assert request_id != "untrusted-client-value"
    assert len(request_id) == 36


def test_each_request_gets_a_unique_request_id():
    first = client.get("/health")
    second = client.get("/health")

    assert first.headers["X-Request-ID"] != second.headers["X-Request-ID"]


def test_unhandled_exception_is_logged_and_redacted(caplog):
    async def broken_endpoint():
        raise RuntimeError("sensitive internal detail")

    app.add_api_route("/_test/unhandled-error", broken_endpoint, methods=["GET"])
    try:
        with caplog.at_level(logging.ERROR, logger="app.middleware"):
            response = client.get("/_test/unhandled-error")
    finally:
        app.router.routes[:] = [
            route for route in app.router.routes
            if getattr(route, "path", None) != "/_test/unhandled-error"
        ]

    assert response.status_code == 500
    assert response.json()["detail"] == "Internal Server Error"
    assert response.headers["X-Request-ID"] == response.json()["request_id"]
    assert "sensitive internal detail" not in response.text
    assert any("Unhandled request exception" in record.message for record in caplog.records)



def test_security_headers_present():
    from fastapi.testclient import TestClient
    from app.main import app
    client = TestClient(app)
    r = client.get("/health")
    assert r.headers.get("X-Content-Type-Options") == "nosniff"
    assert r.headers.get("X-Frame-Options") == "DENY"
    assert r.headers.get("Referrer-Policy") == "no-referrer"
    assert "X-Request-ID" in r.headers
