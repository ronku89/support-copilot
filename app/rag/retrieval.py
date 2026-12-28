from uuid import UUID

from sqlalchemy import select, text

from app.observability import observe
from app.db.models import Chunk, Document
from app.db.session import tenant_session
from app.rag.embeddings import embed
from app.rag.reranking import rerank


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


@observe(name='retrieval', capture_input=False, capture_output=False)
def search(tenant_id: UUID, question: str, limit: int = 5) -> list[dict]:
    vector = embed([question], "RETRIEVAL_QUERY")[0]

    with tenant_session(tenant_id) as session:
        by_meaning = session.scalars(
            select(Chunk.id)
            .order_by(Chunk.embedding.cosine_distance(vector))
            .limit(20)
        ).all()

        by_words = session.scalars(
            KEYWORD_SQL, {"q": question}
        ).all()

        candidates = rrf([by_meaning, by_words])[:20]

        if not candidates:
            return []

        rows = session.execute(
            select(
                Chunk.id,
                Chunk.content,
                Chunk.page,
                Document.title
            )
            .join(Document, Document.id == Chunk.document_id)
            .where(Chunk.id.in_(candidates))
        ).all()

    found = {
        row.id: {
            "title": row.title,
            "page": row.page,
            "content": row.content
        }
        for row in rows
    }

    documents = [found[i] for i in candidates if i in found]

    return rerank(question, documents, limit)
