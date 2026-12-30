from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import Chunk


def nearest_chunk_ids(session: Session, vector: list[float], tenant_id, limit: int = 20) -> list:
    # keep scanning the index until enough rows survive row level security
    session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    query = (
        select(Chunk.id)
        .where(Chunk.tenant_id == tenant_id)
        .order_by(Chunk.embedding.cosine_distance(vector))
        .limit(limit)
    )
    return list(session.scalars(query))
