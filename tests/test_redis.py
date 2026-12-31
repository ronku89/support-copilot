from uuid import uuid4

import pytest
from fastapi import HTTPException

from app.api.limits import check_limit
from app.rag import cache


def test_rate_limit_blocks_extra_requests():
    key = f"test:{uuid4()}"
    check_limit(key, 2)
    check_limit(key, 2)
    with pytest.raises(HTTPException) as error:
        check_limit(key, 2)
    assert error.value.status_code == 429


def test_cache_is_per_tenant_and_invalidated(monkeypatch):
    calls = []

    def fake(tenant_id, question, *args, **kwargs):
        calls.append(tenant_id)
        return {"answer": "a", "citations": [{"title": "x"}]}

    monkeypatch.setattr(cache, "answer_question", fake)
    a, b = uuid4(), uuid4()
    cache.cached_answer(a, "Refund days?")
    cache.cached_answer(a, "  refund   DAYS? ")
    assert len(calls) == 1
    cache.cached_answer(b, "Refund days?")
    assert len(calls) == 2
    cache.invalidate(a)
    cache.cached_answer(a, "Refund days?")
    assert len(calls) == 3

def test_login_limits_have_separate_ip_and_account_scopes(monkeypatch):
    from app.api import limits

    calls = []

    def fake_check_limit(key, limit, window=60):
        calls.append((key, limit, window))

    monkeypatch.setattr(limits, "check_limit", fake_check_limit)

    limits.check_login_limits("203.0.113.10", "Asteron", "USER@asteron.com")
    limits.check_login_limits("203.0.113.10", "Asteron", "other@asteron.com")

    assert calls[0][1:] == (30, 60)
    assert calls[1][1:] == (5, 60)
    assert calls[2][1:] == (30, 60)
    assert calls[3][1:] == (5, 60)

    # Same IP shares the IP counter across different accounts.
    assert calls[0][0] == calls[2][0]

    # Different accounts get separate account counters.
    assert calls[1][0] != calls[3][0]

    # Redis keys do not expose raw IP/email values.
    assert "203.0.113.10" not in calls[0][0]
    assert "USER@asteron.com" not in calls[1][0]

def test_account_limit_is_shared_across_different_ips(monkeypatch):
    from app.api import limits

    calls = []

    def fake_check_limit(key, limit, window=60):
        calls.append((key, limit, window))

    monkeypatch.setattr(limits, "check_limit", fake_check_limit)

    limits.check_login_limits("203.0.113.10", "Asteron", "USER@asteron.com")
    limits.check_login_limits("198.51.100.20", "ASTERON", "user@ASTERON.com")

    assert calls[0][0] != calls[2][0]  # Different IP counters
    assert calls[1][0] == calls[3][0]  # Same account counter
    assert calls[1][1] == calls[3][1] == 5


def test_rate_limit_fails_closed_when_redis_is_unavailable(monkeypatch):
    from app.api import limits
    from redis.exceptions import RedisError

    class BrokenPipeline:
        def set(self, *args, **kwargs):
            return self

        def incr(self, *args, **kwargs):
            return self

        def execute(self):
            raise RedisError("Redis unavailable")

    monkeypatch.setattr(
        limits.client, "pipeline", lambda: BrokenPipeline()
    )

    with pytest.raises(HTTPException) as error:
        limits.check_limit(f"test:{uuid4()}", 5)

    assert error.value.status_code == 503
    assert error.value.headers["Retry-After"] == "60"
