from sqlalchemy import text

from app.db.session import engine

with engine.connect() as conn:
    print(conn.execute(text("SELECT version()")).scalar())
    query = "SELECT default_version FROM pg_available_extensions WHERE name = 'vector'"
    print("pgvector:", conn.execute(text(query)).scalar())
