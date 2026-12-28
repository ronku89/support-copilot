from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, select
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Tenant, User
from app.db.session import SessionLocal, tenant_session

owner = create_engine(settings.database_url)


def make_user(tenant_id):
    return User(tenant_id=tenant_id, email="x@test.com",
                password_hash="x", role="customer")


@pytest.fixture
def two_tenants():
    a, b = uuid4(), uuid4()
    with Session(owner) as s, s.begin():
        s.add_all([Tenant(id=i, name="test", slug=i.hex) for i in (a, b)])
    yield a, b
    with owner.begin() as conn:
        conn.execute(delete(User).where(User.tenant_id.in_([a, b])))
        conn.execute(delete(Tenant).where(Tenant.id.in_([a, b])))


def test_other_tenant_cannot_read(two_tenants):
    a, b = two_tenants
    with tenant_session(a) as s:
        s.add(make_user(a))
    with tenant_session(a) as s:
        assert len(s.scalars(select(User)).all()) == 1
    with tenant_session(b) as s:
        assert s.scalars(select(User)).all() == []
    with SessionLocal() as s:
        assert s.scalars(select(User)).all() == []


def test_cannot_write_into_other_tenant(two_tenants):
    a, b = two_tenants
    with pytest.raises(ProgrammingError):
        with tenant_session(a) as s:
            s.add(make_user(b))
