from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import hasher
from app.db.models import Chunk, Document, Tenant, User
from app.db.session import tenant_session
from app.main import app
from app.rag.answer import LLMAnswer

client = TestClient(app)
owner = create_engine(settings.database_url)


def login(company: str) -> str:
    response = client.post(
        "/auth/login",
        json={
            "company": company,
            "email": f"admin@{company}.test",
            "password": settings.seed_password,
        },
    )
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


@pytest.fixture
def test_tenants():
    primary_id = uuid4()
    other_id = uuid4()

    primary_slug = f"test-{primary_id.hex}"
    other_slug = f"test-{other_id.hex}"

    password_hash = hasher.hash(settings.seed_password)

    with Session(owner) as session, session.begin():
        session.add_all([
            Tenant(
                id=primary_id,
                name="Test Retailer",
                slug=primary_slug,
                refund_window_days=7,
            ),
            Tenant(
                id=other_id,
                name="Other Retailer",
                slug=other_slug,
                refund_window_days=7,
            ),
        ])
        session.flush()

        session.add_all([
            User(
                tenant_id=primary_id,
                email=f"admin@{primary_slug}.test",
                password_hash=password_hash,
                role="admin",
            ),
            User(
                tenant_id=other_id,
                email=f"admin@{other_slug}.test",
                password_hash=password_hash,
                role="admin",
            ),
        ])

    yield {
        "primary_id": primary_id,
        "other_id": other_id,
        "primary_slug": primary_slug,
        "other_slug": other_slug,
    }

    with owner.begin() as conn:
        conn.execute(
            delete(Chunk).where(
                Chunk.tenant_id.in_([primary_id, other_id])
            )
        )
        conn.execute(
            delete(Document).where(
                Document.tenant_id.in_([primary_id, other_id])
            )
        )
        conn.execute(
            delete(User).where(
                User.tenant_id.in_([primary_id, other_id])
            )
        )
        conn.execute(
            delete(Tenant).where(
                Tenant.id.in_([primary_id, other_id])
            )
        )


@pytest.fixture
def other_tenant_policy(test_tenants):
    tenant_id = test_tenants["other_id"]
    document_id = uuid4()
    chunk_id = uuid4()

    with tenant_session(tenant_id) as session:
        session.add(Document(
            id=document_id,
            tenant_id=tenant_id,
            title="other_retailer_refund_policy.md",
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
            content="Other retailer refunds are issued as store credit only.",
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


def test_tenant_cannot_retrieve_another_tenant_policy(
    monkeypatch,
    test_tenants,
    other_tenant_policy,
):
    mock_gemini(
        monkeypatch,
        found=True,
        answer="Refund policy information.",
        source_numbers=[1],
    )

    token = login(test_tenants["primary_slug"])

    response = client.post(
        "/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "Are refunds given as store credit?"},
    )

    assert response.status_code == 200, response.text
    result = response.json()

    assert "other_retailer_refund_policy.md" not in [
        citation["title"] for citation in result["citations"]
    ]


def test_unknown_question_returns_no_citations(
    monkeypatch,
    test_tenants,
):
    mock_gemini(
        monkeypatch,
        found=False,
        answer="",
        source_numbers=[],
    )

    token = login(test_tenants["primary_slug"])

    response = client.post(
        "/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "What is the CEO's personal phone number?"},
    )

    assert response.status_code == 200, response.text
    result = response.json()

    assert result["citations"] == []
    assert result["answer"] == "I don't know based on the company documents."


def test_document_upload_redacts_pii_before_embedding_and_storage(
    monkeypatch,
    test_tenants,
):
    token = login(test_tenants["primary_slug"])
    tenant_id = test_tenants["primary_id"]

    embedded_text = []

    def fake_embed(texts):
        embedded_text.extend(texts)
        return [[0.01] * 768 for _ in texts]

    monkeypatch.setattr("app.api.documents.embed", fake_embed)

    response = client.post(
        "/documents",
        headers={"Authorization": f"Bearer {token}"},
        files={
            "file": (
                "privacy-test.txt",
                b"Contact person@example.com or call 9876543210 for help.",
                "text/plain",
            )
        },
    )

    assert response.status_code == 201, response.text
    assert embedded_text
    assert all("[EMAIL]" in item and "[PHONE]" in item for item in embedded_text)
    assert all("person@example.com" not in item for item in embedded_text)
    assert all("9876543210" not in item for item in embedded_text)

    document_id = response.json()["id"]
    try:
        with tenant_session(tenant_id) as session:
            chunks = session.scalars(
                select(Chunk).where(Chunk.document_id == document_id)
            ).all()
            assert chunks
            assert all("[EMAIL]" in chunk.content for chunk in chunks)
            assert all("[PHONE]" in chunk.content for chunk in chunks)
            assert all("person@example.com" not in chunk.content for chunk in chunks)
    finally:
        with owner.begin() as conn:
            conn.execute(delete(Chunk).where(Chunk.document_id == document_id))
            conn.execute(delete(Document).where(Document.id == document_id))
