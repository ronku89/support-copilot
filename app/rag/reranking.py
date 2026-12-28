from flashrank import Ranker, RerankRequest
from app.core.config import settings

ranker = Ranker(
    model_name=settings.reranker_model,
    cache_dir="data/reranker"
)


def rerank(question: str, documents: list[dict], limit: int = 5) -> list[dict]:
    if not documents:
        return []

    passages = [
        {
            "id": str(i),
            "text": doc["content"],
            "meta": doc,
        }
        for i, doc in enumerate(documents)
    ]

    request = RerankRequest(
        query=question,
        passages=passages
    )

    results = ranker.rerank(request)

    return [
        {**result["meta"], "rerank_score": result["score"]}
        for result in results[:limit]
    ]
