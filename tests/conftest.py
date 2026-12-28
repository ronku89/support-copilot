import pytest

from app.core.redis import client


@pytest.fixture(autouse=True)
def clean_redis():
    for pattern in ("rl:*", "answer:*"):
        for key in client.scan_iter(pattern):
            client.delete(key)
