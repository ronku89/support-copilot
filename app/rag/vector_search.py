from sqlalchemy import select, text
from sqlalchemy.orm import Session

from app.db.models import Chunk, Document


def nearest_chunk_ids(
    session: Session,
    vector: list[float],
    tenant_id,
    limit: int = 20,
    allowed_visibilities: list[str] | None = None,
) -> list:
    # keep scanning the index until enough rows survive row level security
    session.execute(text("SET LOCAL hnsw.iterative_scan = relaxed_order"))
    query = (
        select(Chunk.id)
        .join(Document, Document.id == Chunk.document_id)
        .where(Chunk.tenant_id == tenant_id, Document.tenant_id == tenant_id)
        .order_by(Chunk.embedding.cosine_distance(vector))
        .limit(limit)
    )
    if allowed_visibilities is not None:
        query = query.where(Document.visibility.in_(allowed_visibilities))
    return list(session.scalars(query))
