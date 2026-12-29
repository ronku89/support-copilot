from contextlib import contextmanager
from uuid import UUID

from langgraph.checkpoint.postgres import PostgresSaver
from sqlalchemy import text

from app.core.config import settings
from app.db.session import tenant_session


def register_checkpoint_thread(tenant_id: UUID, thread_id: str) -> None:
    with tenant_session(tenant_id) as session:
        session.execute(
            text("""
                INSERT INTO checkpoint_thread_owners (thread_id, tenant_id)
                VALUES (:thread_id, :tenant_id)
                ON CONFLICT (thread_id) DO NOTHING
            """),
            {"thread_id": thread_id, "tenant_id": tenant_id},
        )

        owner = session.execute(
            text("""
                SELECT tenant_id
                FROM checkpoint_thread_owners
                WHERE thread_id = :thread_id
            """),
            {"thread_id": thread_id},
        ).scalar_one_or_none()

        if owner != tenant_id:
            raise PermissionError("Checkpoint thread ownership mismatch")


@contextmanager
def checkpointer(tenant_id: UUID):
    url = settings.app_database_url.replace("+psycopg", "")

    with PostgresSaver.from_conn_string(url) as saver:
        saver.conn.execute(
            "SELECT set_config('app.tenant_id', %s, false)",
            (str(tenant_id),),
        )
        try:
            yield saver
        finally:
            saver.conn.execute("SELECT set_config('app.tenant_id', '', false)")
