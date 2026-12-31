from uuid import UUID

from sqlalchemy import select, text

from app.observability import observe
from app.db.models import Chunk, Document
from app.db.session import tenant_session
from app.rag.embeddings import embed
from app.rag.reranking import rerank
from app.rag.vector_search import nearest_chunk_ids


KEYWORD_SQL = text("""
    WITH q AS (
        SELECT replace(plainto_tsquery('english', :q)::text, '&', '|')::tsquery AS query
    )
    SELECT chunks.id FROM chunks, documents, q
    WHERE chunks.tenant_id = :tenant_id
      AND documents.tenant_id = :tenant_id
      AND documents.id = chunks.document_id
      AND documents.visibility = ANY(:visibilities)
      AND chunks.search_vector @@ q.query
    ORDER BY ts_rank_cd(chunks.search_vector, q.query) DESC
    LIMIT 20
""")


def rrf(rankings: list[list], k: int = 60) -> list:
    scores = {}

    for ranking in rankings:
        for rank, item in enumerate(ranking, 1):
            scores[item] = scores.get(item, 0) + 1 / (k + rank)

    return sorted(scores, key=scores.get, reverse=True)


@observe(name='retrieval', capture_input=False, capture_output=False)
def search(tenant_id: UUID, question: str, limit: int = 5,
           allowed_visibilities: list[str] | None = None) -> list[dict]:
    if allowed_visibilities is None:
        allowed_visibilities = ["public"]
    vector = embed([question], "RETRIEVAL_QUERY")[0]

    with tenant_session(tenant_id) as session:
        by_meaning = nearest_chunk_ids(
            session, vector, tenant_id, allowed_visibilities=allowed_visibilities
        )

        by_words = session.scalars(
            KEYWORD_SQL,
            {"q": question, "tenant_id": str(tenant_id),
             "visibilities": allowed_visibilities},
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
            .where(
                Chunk.tenant_id == tenant_id,
                Document.tenant_id == tenant_id,
                Document.visibility.in_(allowed_visibilities),
                Chunk.id.in_(candidates),
            )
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
