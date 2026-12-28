import logging

from fastapi import Depends, HTTPException
from redis.exceptions import RedisError

from app.api.deps import current_user
from app.core.redis import client
from app.db.models import User

logger = logging.getLogger(__name__)


def check_limit(key: str, limit: int, window: int = 60) -> None:
    try:
        pipe = client.pipeline()
        pipe.set(f"rl:{key}", 0, ex=window, nx=True)
        pipe.incr(f"rl:{key}")
        count = pipe.execute()[1]
    except RedisError:
        logger.warning("Redis down, rate limit skipped")
        return
    if count > limit:
        raise HTTPException(429, "Too many requests",
                            headers={"Retry-After": str(window)})


def chat_limit(user: User = Depends(current_user)) -> User:
    check_limit(f"chat:{user.id}", 20)
    return user
