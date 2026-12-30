from datetime import datetime, timedelta, timezone

import jwt
from pwdlib import PasswordHash

from app.core.config import settings

hasher = PasswordHash.recommended()
DUMMY_HASH = hasher.hash("dummy-password")


TOKEN_ISSUER = "support-copilot"
TOKEN_AUDIENCE = "support-copilot-api"


def create_token(user_id: str, tenant_id: str) -> str:
    expires = datetime.now(timezone.utc) + timedelta(minutes=settings.token_minutes)
    payload = {
        "sub": user_id,
        "tid": tenant_id,
        "exp": expires,
        "iss": TOKEN_ISSUER,
        "aud": TOKEN_AUDIENCE,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm="HS256")


def read_token(token: str) -> dict:
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=["HS256"],
        issuer=TOKEN_ISSUER,
        audience=TOKEN_AUDIENCE,
        options={"require": ["sub", "tid", "exp", "iss", "aud"]},
    )
