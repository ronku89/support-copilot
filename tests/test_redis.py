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

    def fake(tenant_id, question):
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

    limits.check_login_limits("203.0.113.10", "Acme", "USER@acme.com")
    limits.check_login_limits("203.0.113.10", "Acme", "other@acme.com")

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
    assert "USER@acme.com" not in calls[1][0]
