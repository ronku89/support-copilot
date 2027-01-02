from uuid import UUID

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.core.security import read_token
from app.db.models import User
from app.db.session import tenant_session

bearer = HTTPBearer()


def current_user(creds: HTTPAuthorizationCredentials = Depends(bearer)) -> User:
    error = HTTPException(401, "Invalid or expired token")
    try:
        data = read_token(creds.credentials)
        user_id, tenant_id = UUID(data["sub"]), UUID(data["tid"])
    except (jwt.InvalidTokenError, ValueError):
        raise error
    with tenant_session(tenant_id) as session:
        user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise error
    return user


def require_role(*roles: str):
    def check(user: User = Depends(current_user)) -> User:
        if user.role not in roles:
            raise HTTPException(403, "Not allowed")
        return user
    return check
