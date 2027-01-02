import hashlib
import json
import logging
from uuid import UUID

from redis.exceptions import RedisError

from app.core.redis import client
from app.rag.answer import answer_question

logger = logging.getLogger(__name__)


def cached_answer(tenant_id: UUID, question: str, visibility_scope: str = "public") -> dict:
    digest = hashlib.sha256(" ".join(question.lower().split()).encode()).hexdigest()
    try:
        version = client.get(f"docs_version:{tenant_id}") or "0"
        key = f"answer:{tenant_id}:{visibility_scope}:{version}:{digest}"
        hit = client.get(key)
        if hit:
            return json.loads(hit)
    except RedisError:
        return answer_question(tenant_id, question, visibility_scope)
    result = answer_question(tenant_id, question, visibility_scope)
    if result["citations"]:
        try:
            client.set(key, json.dumps(result), ex=3600)
        except RedisError:
            logger.warning("Redis down, answer not cached")
    return result


def invalidate(tenant_id: UUID) -> None:
    try:
        client.incr(f"docs_version:{tenant_id}")
    except RedisError:
        logger.warning("Redis down, cache not invalidated")
