import os

from alembic import context
from pgvector.sqlalchemy import Vector
from sqlalchemy import create_engine

from app.core.config import settings
from app.db.models import Base


def render_item(type_, obj, autogen_context):
    if type_ == "type" and isinstance(obj, Vector):
        autogen_context.imports.add("from pgvector.sqlalchemy import Vector")
        return f"Vector({obj.dim})"
    return False


database_url = os.getenv("DATABASE_URL") or settings.database_url
engine = create_engine(database_url)

with engine.connect() as connection:
    context.configure(
        connection=connection,
        target_metadata=Base.metadata,
        render_item=render_item,
    )
    with context.begin_transaction():
        context.run_migrations()
