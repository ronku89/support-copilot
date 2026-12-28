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
