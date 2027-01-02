import logging

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy import select

from app.api.deps import current_user
from app.api.limits import check_login_limits, get_client_ip
from app.core.security import DUMMY_HASH, create_token, hasher
from app.db.models import Tenant, User
from app.db.session import SessionLocal, tenant_session

router = APIRouter()
logger = logging.getLogger(__name__)


class LoginIn(BaseModel):
    company: str = Field(max_length=50)
    email: str = Field(max_length=200)
    password: str = Field(max_length=100)


@router.post("/auth/login")
def login(body: LoginIn, request: Request):
    client_ip = get_client_ip(request)
    check_login_limits(client_ip, body.company, body.email)

    with SessionLocal() as session:
        tenant = session.scalar(select(Tenant).where(Tenant.slug == body.company))

    user = None
    if tenant:
        with tenant_session(tenant.id) as session:
            user = session.scalar(
                select(User).where(User.email == body.email.lower())
            )

    valid = hasher.verify(
        body.password,
        user.password_hash if user else DUMMY_HASH,
    )

    if not user or not valid or not user.is_active:
        logger.warning(
            "Failed login attempt company=%s email_present=%s",
            body.company[:50], bool(body.email),
        )
        raise HTTPException(401, "Wrong company, email or password")

    token = create_token(str(user.id), str(user.tenant_id))
    return {"access_token": token, "token_type": "bearer"}


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"email": user.email, "role": user.role, "tenant_id": user.tenant_id}

