from starlette.requests import Request

from app.api.limits import get_client_ip
from app.core.config import settings


def make_request(forwarded: str) -> Request:
    return Request({"type": "http", "client": ("10.0.0.1", 1234),
                    "headers": [(b"x-forwarded-for", forwarded.encode())]})


def test_header_ignored_without_trusted_proxy(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_hops", 0)
    assert get_client_ip(make_request("1.1.1.1")) == "10.0.0.1"


def test_fake_left_entry_is_not_used(monkeypatch):
    monkeypatch.setattr(settings, "trusted_proxy_hops", 1)
    assert get_client_ip(make_request("6.6.6.6, 2.2.2.2")) == "2.2.2.2"
