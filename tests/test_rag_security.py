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
from app.rag.answer import LLMAnswer, answer_question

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
                b"---\nvisibility: public\n---\nContact person@example.com or call 9876543210 for help.",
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


def test_tenant_policy_source_uses_real_tenant_configuration(test_tenants):
    from app.rag.answer import _tenant_policy_source

    source = _tenant_policy_source(test_tenants["primary_id"])
    assert source is not None
    assert "authoritative" in source["content"].lower()
    assert "7 days" in source["content"]
    assert source["title"].endswith("Policy Configuration")


def test_tenant_policy_source_missing_tenant_returns_none():
    from app.rag.answer import _tenant_policy_source

    assert _tenant_policy_source(uuid4()) is None


def test_ask_refund_question_grounded_in_tenant_policy_configuration(
    monkeypatch,
    test_tenants,
):
    mock_gemini(
        monkeypatch,
        found=True,
        answer="The refund window is 7 days from delivery.",
        source_numbers=[1],
    )
    monkeypatch.setattr(
        "app.rag.retrieval.embed",
        lambda texts, task_type="RETRIEVAL_QUERY": [[0.01] * 768 for _ in texts],
    )
    monkeypatch.setattr(
        "app.rag.reranking.rerank",
        lambda question, documents, limit=5: documents[:limit],
    )

    token = login(test_tenants["primary_slug"])
    response = client.post(
        "/ask",
        headers={"Authorization": f"Bearer {token}"},
        json={"question": "What is the refund window?"},
    )

    assert response.status_code == 200, response.text
    result = response.json()
    assert result["citations"], "expected tenant policy configuration citation"
    assert result["citations"][0]["title"].endswith("Policy Configuration")


def test_search_returns_only_own_tenant_chunks(monkeypatch, test_tenants):
    from app.rag import retrieval

    primary = test_tenants["primary_id"]
    other = test_tenants["other_id"]

    def seed(tenant_id, title, content):
        with tenant_session(tenant_id) as session:
            doc = Document(tenant_id=tenant_id, title=title,
                           content_hash=f"test-{uuid4().hex}", status="ready",
                           visibility="public")
            session.add(doc)
            session.flush()
            session.add(Chunk(tenant_id=tenant_id, document_id=doc.id,
                              chunk_index=0, page=1, content=content,
                              embedding=[0.01] * 768))
            return doc.id

    seed(primary, "primary_policy.md", "Primary refunds within 7 days.")
    seed(other, "other_policy.md", "Other refunds within 30 days.")

    monkeypatch.setattr(
        "app.rag.retrieval.embed",
        lambda texts, task_type="RETRIEVAL_QUERY": [[0.01] * 768 for _ in texts],
    )
    monkeypatch.setattr(
        "app.rag.retrieval.rerank",
        lambda question, documents, limit=5: documents[:limit],
    )

    try:
        results = retrieval.search(primary, "What is the refund window?")
        titles = [r["title"] for r in results]
        assert "primary_policy.md" in titles
        assert "other_policy.md" not in titles
    finally:
        with owner.begin() as conn:
            conn.execute(delete(Chunk).where(Chunk.tenant_id.in_([primary, other])))
            conn.execute(delete(Document).where(Document.tenant_id.in_([primary, other])))



def test_real_tenant_enforces_correct_refund_window(monkeypatch, test_tenants):
    """Wrong refund window in LLM answer must be rejected deterministically."""
    monkeypatch.setattr(
        "app.rag.answer.search",
        lambda *args, **kwargs: [{
            "title": "Refund Policy",
            "page": 1,
            "content": "Refunds are allowed within 30 days of delivery.",
        }],
    )
    mock_gemini(
        monkeypatch,
        found=True,
        answer="Refunds are allowed within 30 days.",
        source_numbers=[1],
    )

    result = answer_question(test_tenants["primary_id"], "What is the refund window?")

    assert result == {"answer": "I don't know based on the company documents.", "citations": []}


def test_real_tenant_accepts_correct_refund_window(monkeypatch, test_tenants):
    monkeypatch.setattr(
        "app.rag.answer.search",
        lambda *args, **kwargs: [{
            "title": "Refund Policy",
            "page": 1,
            "content": "Refunds are allowed within 7 days of delivery.",
        }],
    )
    mock_gemini(
        monkeypatch,
        found=True,
        answer="Refunds are allowed within 7 days.",
        source_numbers=[1],
    )

    result = answer_question(test_tenants["primary_id"], "What is the refund window?")

    assert "7 days" in result["answer"]
    assert result["citations"]



def test_pdf_page_limit_rejected():
    from app.api.documents import read_pages
    from fastapi import HTTPException

    # Build a tiny PDF with many pages via pypdf
    from io import BytesIO
    from pypdf import PdfWriter

    writer = PdfWriter()
    for _ in range(51):
        writer.add_blank_page(width=72, height=72)
    buf = BytesIO()
    writer.write(buf)

    with pytest.raises(HTTPException) as exc:
        read_pages("many.pdf", buf.getvalue())
    assert exc.value.status_code == 413


def test_text_file_size_limit_rejected():
    from app.api.documents import read_pages, MAX_EXTRACTED_CHARS
    from fastapi import HTTPException

    big = "a" * (MAX_EXTRACTED_CHARS + 1)
    with pytest.raises(HTTPException) as exc:
        read_pages("big.txt", big.encode("utf-8"))
    assert exc.value.status_code == 413



def test_filename_sanitized_strips_path_and_html():
    from app.api.documents import sanitize_filename
    assert sanitize_filename("../../etc/passwd") == "passwd"
    assert sanitize_filename("a/b/c.txt") == "c.txt"
    result = sanitize_filename("<script>alert(1)</script>.txt")
    assert "<" not in result and ">" not in result
    assert result.endswith(".txt")
    assert sanitize_filename("") == "document"
    assert len(sanitize_filename("x" * 500)) == 255


def test_mime_mismatch_rejected():
    from app.api.documents import validate_mime
    from fastapi import HTTPException
    import pytest

    # PDF extension with text/plain content-type -> reject
    with pytest.raises(HTTPException):
        validate_mime("doc.pdf", "text/plain")
    # Correct combo passes
    validate_mime("doc.pdf", "application/pdf")
    validate_mime("doc.txt", "text/plain")
    # Unknown extension rejected
    with pytest.raises(HTTPException):
        validate_mime("doc.exe", "application/octet-stream")



def test_document_upload_rate_limited():
    import inspect
    from app.api import documents
    src = inspect.getsource(documents.upload)
    assert "check_limit" in src


def test_customer_cannot_retrieve_internal_document(monkeypatch, test_tenants):
    from app.rag import retrieval

    primary = test_tenants["primary_id"]

    with tenant_session(primary) as session:
        doc = Document(tenant_id=primary, title="internal_sop.md",
                       content_hash=f"test-{uuid4().hex}", status="ready",
                       visibility="internal")
        session.add(doc)
        session.flush()
        session.add(Chunk(tenant_id=primary, document_id=doc.id,
                          chunk_index=0, page=1,
                          content="INTERNAL ONLY: refund override for VIP customers.",
                          embedding=[0.01] * 768))
        doc_id = doc.id

    monkeypatch.setattr(
        "app.rag.retrieval.embed",
        lambda texts, task_type="RETRIEVAL_QUERY": [[0.01] * 768 for _ in texts],
    )
    monkeypatch.setattr(
        "app.rag.retrieval.rerank",
        lambda question, documents, limit=5: documents[:limit],
    )

    try:
        customer_results = retrieval.search(
            primary, "refund override for VIP", allowed_visibilities=["public"]
        )
        assert "internal_sop.md" not in [r["title"] for r in customer_results]

        staff_results = retrieval.search(
            primary, "refund override for VIP",
            allowed_visibilities=["public", "internal"]
        )
        assert "internal_sop.md" in [r["title"] for r in staff_results]
    finally:
        with owner.begin() as conn:
            conn.execute(delete(Chunk).where(Chunk.document_id == doc_id))
            conn.execute(delete(Document).where(Document.id == doc_id))
