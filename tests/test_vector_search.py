from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, text
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import Chunk, Document, Tenant
from app.db.session import tenant_session
from app.rag.vector_search import nearest_chunk_ids

owner = create_engine(settings.database_url)
NEAR = [1.0] * 384 + [0.0] * 384
FAR = [0.0] * 384 + [1.0] * 384


@pytest.fixture
def big_and_small_tenant():
    big, small = uuid4(), uuid4()
    with Session(owner) as s, s.begin():
        for tenant_id, count, base in ((big, 500, NEAR), (small, 5, FAR)):
            document_id = uuid4()
            s.add(Tenant(id=tenant_id, name="test", slug=tenant_id.hex))
            s.flush()
            s.add(Document(id=document_id, tenant_id=tenant_id, title="t",
                           content_hash=document_id.hex, status="ready"))
            s.flush()
            s.add_all([Chunk(tenant_id=tenant_id, document_id=document_id,
                             chunk_index=i, content="x",
                             embedding=[v + (i % 50) * 0.001 for v in base])
                       for i in range(count)])
    yield small
    with owner.begin() as conn:
        for model in (Chunk, Document):
            conn.execute(delete(model).where(model.tenant_id.in_([big, small])))
        conn.execute(delete(Tenant).where(Tenant.id.in_([big, small])))


def test_small_tenant_still_gets_results_from_index(big_and_small_tenant):
    with tenant_session(big_and_small_tenant) as s:
        for option in ("enable_seqscan", "enable_bitmapscan", "enable_sort"):
            s.execute(text(f"SET LOCAL {option} = off"))
        assert len(nearest_chunk_ids(s, NEAR)) == 5
