import hashlib
import logging

from fastapi import Depends, HTTPException, Request
from redis.exceptions import RedisError

from app.api.deps import current_user, require_role
from app.core.config import settings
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
        logger.exception("Redis unavailable; rate-limit check failed")
        raise HTTPException(
            status_code=503,
            detail="Rate limiting service temporarily unavailable",
            headers={"Retry-After": str(window)},
        ) from None

    if count > limit:
        raise HTTPException(
            status_code=429,
            detail="Too many requests",
            headers={"Retry-After": str(window)},
        )


def get_client_ip(request: Request) -> str:
    hops = settings.trusted_proxy_hops
    if hops > 0:
        header = ",".join(request.headers.getlist("x-forwarded-for"))
        forwarded = [part.strip() for part in header.split(",") if part.strip()]
        # count from the right: entries on the left can be faked by the caller
        if len(forwarded) >= hops:
            return forwarded[-hops]
    return request.client.host if request.client else "unknown"


def check_login_limits(client_ip: str, company: str, email: str) -> None:
    normalized_ip = client_ip or "unknown"
    normalized_company = company.strip().lower()
    normalized_email = email.strip().lower()

    ip_hash = hashlib.sha256(normalized_ip.encode()).hexdigest()
    account_identity = f"{normalized_company}\0{normalized_email}"
    account_hash = hashlib.sha256(account_identity.encode()).hexdigest()

    check_limit(f"login:ip:{ip_hash}", 30)
    check_limit(f"login:account:{account_hash}", 5)


def chat_limit(user: User = Depends(current_user)) -> User:
    check_limit(f"chat:{user.id}", 20)
    return user


def customer_chat_limit(user: User = Depends(require_role("customer"))) -> User:
    check_limit(f"chat:{user.id}", 20)
    return user

