from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, select, text
from sqlalchemy.exc import ProgrammingError
from sqlalchemy.orm import Session

from psycopg.errors import InsufficientPrivilege

from app.agent.checkpoint import checkpointer, register_checkpoint_thread
from app.core.config import settings
from app.db.models import Tenant, User
from app.db.session import SessionLocal, tenant_session

owner = create_engine(settings.database_url)


def make_user(tenant_id):
    return User(tenant_id=tenant_id, email="x@test.com", password_hash="x", role="customer", customer_type="retail")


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


def test_checkpoint_data_is_tenant_isolated(two_tenants):
    a, b = two_tenants
    thread_id = f"tenant-test-{uuid4()}"
    legacy_thread_id = f"legacy-test-{uuid4()}"

    try:
        register_checkpoint_thread(a, thread_id)

        with owner.begin() as conn:
            for tid in (thread_id, legacy_thread_id):
                conn.execute(
                    text("""
                    INSERT INTO checkpoints (
                        thread_id, checkpoint_ns, checkpoint_id,
                        checkpoint, metadata
                    )
                    VALUES (
                        :tid, '', 'test-checkpoint',
                        '{}'::jsonb, '{}'::jsonb
                    )
                """),
                    {"tid": tid},
                )

        # Tenant A can read its own checkpoint.
        with checkpointer(a) as saver:
            rows = saver.conn.execute(
                "SELECT thread_id FROM checkpoints WHERE thread_id = %s",
                (thread_id,),
            ).fetchall()
            assert len(rows) == 1

            # Legacy unregistered checkpoint remains invisible.
            legacy = saver.conn.execute(
                "SELECT thread_id FROM checkpoints WHERE thread_id = %s",
                (legacy_thread_id,),
            ).fetchall()
            assert legacy == []

        # Tenant B cannot read tenant A's checkpoint.
        with checkpointer(b) as saver:
            rows = saver.conn.execute(
                "SELECT thread_id FROM checkpoints WHERE thread_id = %s",
                (thread_id,),
            ).fetchall()
            assert rows == []

            # Tenant B cannot create a checkpoint under A's thread.
            with pytest.raises(InsufficientPrivilege):
                saver.conn.execute(
                    """
                    INSERT INTO checkpoints (
                        thread_id, checkpoint_ns, checkpoint_id,
                        checkpoint, metadata
                    )
                    VALUES (
                        %s, '', 'unauthorized-checkpoint',
                        '{}'::jsonb, '{}'::jsonb
                    )
                """,
                    (thread_id,),
                )

    finally:
        # Cleanup using database owner; preserve all unrelated data.
        with owner.begin() as conn:
            for table in (
                "checkpoint_writes",
                "checkpoint_blobs",
                "checkpoints",
                "checkpoint_thread_owners",
            ):
                conn.execute(
                    text(f"DELETE FROM {table} WHERE thread_id = :tid"),
                    {"tid": thread_id},
                )
            conn.execute(
                text("DELETE FROM checkpoints WHERE thread_id = :tid"),
                {"tid": legacy_thread_id},
            )


def test_same_tenant_can_register_checkpoint_thread_twice(two_tenants):
    a, _ = two_tenants
    thread_id = f"repeat-test-{uuid4()}"

    try:
        register_checkpoint_thread(a, thread_id)
        register_checkpoint_thread(a, thread_id)

        with owner.begin() as conn:
            count = conn.execute(
                text("""
                    SELECT COUNT(*)
                    FROM checkpoint_thread_owners
                    WHERE thread_id = :tid AND tenant_id = :tenant_id
                """),
                {"tid": thread_id, "tenant_id": a},
            ).scalar_one()

        assert count == 1
    finally:
        with owner.begin() as conn:
            conn.execute(
                text("DELETE FROM checkpoint_thread_owners WHERE thread_id = :tid"),
                {"tid": thread_id},
            )


def test_other_tenant_cannot_claim_existing_checkpoint_thread(two_tenants):
    a, b = two_tenants
    thread_id = f"ownership-test-{uuid4()}"

    try:
        register_checkpoint_thread(a, thread_id)

        with pytest.raises(PermissionError, match="ownership mismatch"):
            register_checkpoint_thread(b, thread_id)
    finally:
        with owner.begin() as conn:
            conn.execute(
                text("DELETE FROM checkpoint_thread_owners WHERE thread_id = :tid"),
                {"tid": thread_id},
            )
