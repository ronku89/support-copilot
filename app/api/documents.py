import hashlib
from io import BytesIO

from fastapi import APIRouter, Depends, HTTPException, UploadFile
from google.genai import errors
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import require_role
from app.api.limits import check_limit
from app.db.models import Chunk, Document, User
from app.db.session import tenant_session
from app.guardrails import is_injection, redact
from app.rag.cache import invalidate
from app.rag.chunking import split_text
from app.rag.embeddings import embed

router = APIRouter(prefix="/documents", tags=["documents"])
MAX_BYTES = 2 * 1024 * 1024
MAX_CHUNKS = 100
MAX_PDF_PAGES = 50
MAX_EXTRACTED_CHARS = 500_000


def _read_pdf(data: bytes) -> list[tuple[int | None, str]]:
    reader = PdfReader(BytesIO(data))
    page_count = len(reader.pages)
    if page_count > MAX_PDF_PAGES:
        raise HTTPException(
            413, f"PDF has too many pages (max {MAX_PDF_PAGES})"
        )
    pages: list[tuple[int | None, str]] = []
    total_chars = 0
    for n, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ""
        total_chars += len(text)
        if total_chars > MAX_EXTRACTED_CHARS:
            raise HTTPException(
                413, f"Extracted text too large (max {MAX_EXTRACTED_CHARS} characters)"
            )
        pages.append((n, text))
    return pages


def parse_frontmatter(text: str) -> tuple[str, str]:
    """Return (visibility, body). Visibility must be public or internal."""
    if not text.startswith("---"):
        raise HTTPException(400, "Document must start with frontmatter (visibility)")
    lines = text.splitlines()
    if len(lines) < 3 or lines[0].strip() != "---":
        raise HTTPException(400, "Invalid frontmatter")
    end = None
    for i in range(1, len(lines)):
        if lines[i].strip() == "---":
            end = i
            break
    if end is None:
        raise HTTPException(400, "Invalid frontmatter: missing closing ---")
    meta = {}
    for line in lines[1:end]:
        if not line.strip():
            continue
        if ":" not in line:
            raise HTTPException(400, "Invalid frontmatter line")
        k, v = line.split(":", 1)
        meta[k.strip().lower()] = v.strip().strip('"').strip("'").lower()
    visibility = meta.get("visibility")
    if visibility not in ("public", "internal"):
        raise HTTPException(400, "Frontmatter visibility must be public or internal")
    body = "\n".join(lines[end + 1:]).lstrip("\n")
    return visibility, body


ALLOWED_MIME = {
    ".pdf": {"application/pdf"},
    ".txt": {"text/plain", "application/octet-stream"},
    ".md": {"text/plain", "text/markdown", "application/octet-stream"},
}


def sanitize_filename(filename: str) -> str:
    name = (filename or "").replace("\\", "/").split("/")[-1]
    name = name.strip()
    name = "".join(c for c in name if c.isprintable() and c not in "<>\"&'")
    return name[:255] or "document"


def validate_mime(filename: str, content_type: str | None) -> None:
    name = filename.lower()
    ext = next((e for e in ALLOWED_MIME if name.endswith(e)), None)
    if ext is None:
        raise HTTPException(400, "Only .pdf, .txt and .md files")
    if not content_type:
        return
    base = content_type.split(";")[0].strip().lower()
    if base and base not in ALLOWED_MIME[ext]:
        raise HTTPException(400, "File type does not match its extension")


def read_pages(filename: str, data: bytes) -> list[tuple[int | None, str]]:
    name = filename.lower()
    try:
        if name.endswith(".pdf"):
            return _read_pdf(data)
        if name.endswith((".txt", ".md")):
            text = data.decode("utf-8-sig")
            if len(text) > MAX_EXTRACTED_CHARS:
                raise HTTPException(
                    413, f"Text too large (max {MAX_EXTRACTED_CHARS} characters)"
                )
            _, body = parse_frontmatter(text)
            return [(None, body)]
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(400, "Could not read this file")
    raise HTTPException(400, "Only .pdf, .txt and .md files")


@router.post("", status_code=201)
def upload(file: UploadFile, user: User = Depends(require_role("admin"))):
    limit = 60 if user.role == "admin" else 10
    check_limit(f"upload:{user.id}", limit)
    filename = sanitize_filename(file.filename or "")
    validate_mime(filename, file.content_type)
    data = file.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "File is larger than 2 MB")
    raw_text = data.decode("utf-8-sig") if filename.lower().endswith((".txt", ".md")) else None
    visibility = "internal"
    if raw_text is not None:
        visibility, _ = parse_frontmatter(raw_text)
    pages = [
        (page, redact(text))
        for page, text in read_pages(filename, data)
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
            doc = Document(tenant_id=user.tenant_id, title=filename,
                           content_hash=digest, status="ready",
                           visibility=visibility)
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


