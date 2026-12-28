from sqlalchemy import create_engine, text
from langgraph.checkpoint.postgres import PostgresSaver

from app.core.config import settings

with PostgresSaver.from_conn_string(settings.database_url.replace("+psycopg", "")) as saver:
    saver.setup()

with create_engine(settings.database_url).begin() as conn:
    conn.execute(text("GRANT SELECT, INSERT, UPDATE, DELETE ON checkpoints, "
                      "checkpoint_blobs, checkpoint_writes TO copilot_app"))
print("Checkpoint tables ready")
