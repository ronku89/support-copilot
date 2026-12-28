from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Chunk, Document, Tenant
from app.db.session import tenant_session
from app.main import app
from app.rag.answer import LLMAnswer

client = TestClient(app)
owner = create_engine(settings.database_url)


def login(company: str) -> str:
    response = client.post("/auth/login", json={
        "company": company,
        "email": f"admin@{company}.com",
        "password": settings.seed_password,
    })
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@pytest.fixture
def globex_policy():
    with owner.connect() as conn:
        tenant_id = conn.execute(
            select(Tenant.id).where(Tenant.slug == "globex")
        ).scalar_one()

    document_id = uuid4()
    chunk_id = uuid4()

    with tenant_session(tenant_id) as session:
        session.add(Document(
            id=document_id,
            tenant_id=tenant_id,
            title="globex_refund_policy.md",
            content_hash=f"test-{uuid4().hex}",
            status="ready",
        ))
        session.flush()

        session.add(Chunk(
            id=chunk_id,
            tenant_id=tenant_id,
            document_id=document_id,
            chunk_index=0,
            page=1,
            content="Globex refunds are issued as store credit only.",
            embedding=[0.01] * 768,
        ))

    yield

    with owner.begin() as conn:
        conn.execute(delete(Chunk).where(Chunk.id == chunk_id))
        conn.execute(delete(Document).where(Document.id == document_id))


def mock_gemini(monkeypatch, found, answer, source_numbers):
    monkeypatch.setattr(
        "app.rag.retrieval.embed",
        lambda texts, task_type="RETRIEVAL_QUERY": [
            [0.01] * 768 for _ in texts
        ],
    )
    monkeypatch.setattr(
        "app.rag.reranking.rerank",
        lambda question, documents, limit=5: documents[:limit],
    )
    monkeypatch.setattr(
        "app.rag.answer.genai.Client",
        lambda **kwargs: object(),
    )
    monkeypatch.setattr(
        "app.rag.answer.generate",
        lambda *args, **kwargs: SimpleNamespace(
            parsed=LLMAnswer(
                found=found,
                answer=answer,
                source_numbers=source_numbers,
            )
        ),
    )


def test_ask_requires_authentication():
    response = client.post("/ask", json={
        "question": "What is the refund policy?"
    })
    assert response.status_code == 401


def test_acme_cannot_retrieve_globex_policy(monkeypatch, globex_policy):
    mock_gemini(
        monkeypatch,
        found=True,
        answer="Refund policy information.",
        source_numbers=[1],
    )

    token = login("acme")

    response = client.post(
        "/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "Are refunds given as store credit?"},
    )

    assert response.status_code == 200, response.text
    result = response.json()

    assert "globex_refund_policy.md" not in [
        citation["title"] for citation in result["citations"]
    ]


def test_unknown_question_returns_no_citations(monkeypatch):
    mock_gemini(
        monkeypatch,
        found=False,
        answer="",
        source_numbers=[],
    )

    token = login("acme")

    response = client.post(
        "/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "What is the CEO's personal phone number?"},
    )

    assert response.status_code == 200, response.text
    result = response.json()

    assert result["citations"] == []
    assert result["answer"] == "I don't know based on the company documents."
