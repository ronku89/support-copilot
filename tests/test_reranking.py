from app.rag.reranking import rerank


def sample_documents():
    return [
        {
            "title": "Refund Policy",
            "page": 1,
            "content": "Customers can request a refund within 7 days of delivery."
        },
        {
            "title": "Shipping Policy",
            "page": 2,
            "content": "Orders are usually delivered within 5 business days."
        },
        {
            "title": "Return Policy",
            "page": 3,
            "content": "Eligible products can be returned according to company policy."
        }
    ]


def test_reranking_returns_relevant_document_first():
    results = rerank(
        "What is the refund period after delivery?",
        sample_documents(),
        limit=3
    )

    assert results
    assert results[0]["title"] == "Refund Policy"


def test_reranking_respects_limit():
    results = rerank(
        "What is the refund period?",
        sample_documents(),
        limit=2
    )

    assert len(results) == 2


def test_reranking_returns_scores():
    results = rerank(
        "What is the refund period?",
        sample_documents(),
        limit=3
    )

    assert all("rerank_score" in item for item in results)
    scores = [float(item["rerank_score"]) for item in results]
    assert scores == sorted(scores, reverse=True)


def test_reranking_handles_empty_documents():
    assert rerank("What is the refund policy?", []) == []
