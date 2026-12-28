from uuid import UUID

from sqlalchemy import select, text

from app.db.models import Chunk, Document
from app.db.session import tenant_session
from app.rag.embeddings import embed

KEYWORD_SQL = text("""
    WITH q AS (
        SELECT replace(plainto_tsquery('english', :q)::text, '&', '|')::tsquery AS query
    )
    SELECT id FROM chunks, q
    WHERE search_vector @@ q.query
    ORDER BY ts_rank_cd(search_vector, q.query) DESC
    LIMIT 20
""")


def rrf(rankings: list[list], k: int = 60) -> list:
    scores = {}
    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            scores[item] = scores.get(item, 0) + 1 / (k + rank)
    return sorted(scores, key=scores.get, reverse=True)


def search(tenant_id: UUID, question: str, limit: int = 5) -> list[dict]:
    vector = embed([question], "RETRIEVAL_QUERY")[0]
    with tenant_session(tenant_id) as s:
        by_meaning = s.scalars(
            select(Chunk.id).order_by(Chunk.embedding.cosine_distance(vector)).limit(20)
        ).all()
        by_words = s.scalars(KEYWORD_SQL, {"q": question}).all()
        best = rrf([by_meaning, by_words])[:limit]
        rows = s.execute(
            select(Chunk.id, Chunk.content, Chunk.page, Document.title)
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.id.in_(best))
        ).all()
    found = {r.id: {"title": r.title, "page": r.page, "content": r.content} for r in rows}
    return [found[i] for i in best if i in found]
