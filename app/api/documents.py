import hashlib
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from google.genai import errors
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import require_role
from app.db.models import Chunk, Document, User
from app.db.session import tenant_session
from app.guardrails import is_injection, redact
from app.rag.cache import invalidate
from app.rag.chunking import split_text
from app.rag.embeddings import embed

router = APIRouter(prefix="/documents", tags=["documents"])
MAX_BYTES = 2 * 1024 * 1024
MAX_CHUNKS = 100


def read_pages(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    name = filename.lower()
    try:
        if name.endswith(".pdf"):
            reader = PdfReader(BytesIO(data))
            return [(n, p.extract_text() or "") for n, p in enumerate(reader.pages, 1)]
        if name.endswith((".txt", ".md")):
            return [(None, data.decode("utf-8-sig"))]
    except Exception:
        raise HTTPException(400, "Could not read this file")
    raise HTTPException(400, "Only .pdf, .txt and .md files")


@router.post("", status_code=201)
def upload(file: UploadFile, user: User = Depends(require_role("admin"))):
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 2 MB")
    pages = [
        (page, redact(text))
        for page, text in read_pages(file.filename or "", data)
    ]
    pieces = [
        (page, chunk)
        for page, text in pages
        for chunk in split_text(text)
    ]
    if not pieces:
        raise HTTPException(400, "No text found")
    if len(pieces) > MAX_CHUNKS:
        raise HTTPException(413, "Document is too long")

    if any(is_injection(chunk) for _, chunk in pieces):
        raise HTTPException(400, "Document contains instruction-like text")

    digest = hashlib.sha256(data).hexdigest()
    with tenant_session(user.tenant_id) as s:
        if s.scalar(select(Document.id).where(Document.content_hash == digest)):
            raise HTTPException(409, "Document already uploaded")
    try:
        vectors = embed([chunk for _, chunk in pieces])
    except errors.APIError:
        raise HTTPException(502, "Embedding service failed, try again")

    try:
        with tenant_session(user.tenant_id) as s:
            doc = Document(tenant_id=user.tenant_id, title=file.filename,
                           content_hash=digest, status="ready")
            s.add(doc)
            s.flush()
            s.add_all([
                Chunk(tenant_id=user.tenant_id, document_id=doc.id, chunk_index=i,
                      page=page, content=chunk, embedding=vector)
                for i, ((page, chunk), vector) in enumerate(zip(pieces, vectors))])
    except IntegrityError:
        raise HTTPException(409, "Document already uploaded")
    invalidate(user.tenant_id)
    return {"id": doc.id, "title": doc.title, "chunks": len(pieces)}


