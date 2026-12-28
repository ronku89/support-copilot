from contextlib import contextmanager

from langgraph.checkpoint.postgres import PostgresSaver

from app.core.config import settings


@contextmanager
def checkpointer():
    url = settings.app_database_url.replace("+psycopg", "")
    with PostgresSaver.from_conn_string(url) as saver:
        yield saver
