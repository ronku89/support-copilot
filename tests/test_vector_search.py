from uuid import uuid4

import pytest
from sqlalchemy import create_engine, delete, select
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
    yield small, big
    with owner.begin() as conn:
        for model in (Chunk, Document):
            conn.execute(delete(model).where(model.tenant_id.in_([big, small])))
        conn.execute(delete(Tenant).where(Tenant.id.in_([big, small])))


def test_small_tenant_gets_results_for_relevant_query(big_and_small_tenant):
    # Small tenant's own chunks are relevant to the FAR query vector.
    # Production planner uses B-tree + exact search for small tenants,
    # so the query should return all 5 of the small tenant's chunks.
    small, _ = big_and_small_tenant
    with tenant_session(small) as s:
        assert len(nearest_chunk_ids(s, FAR, small)) == 5


def test_nearest_chunk_ids_excludes_other_tenant_chunks(big_and_small_tenant):
    small, big = big_and_small_tenant

    with tenant_session(big) as s:
        big_chunk_ids = set(s.scalars(select(Chunk.id)).all())
    assert big_chunk_ids

    with tenant_session(small) as s:
        small_chunk_ids = set(s.scalars(select(Chunk.id)).all())
        got_small = set(nearest_chunk_ids(s, FAR, small, limit=20))
    assert got_small <= small_chunk_ids
    assert got_small.isdisjoint(big_chunk_ids), "small tenant retrieval leaked big tenant chunks"

    with tenant_session(big) as s:
        got_big = set(nearest_chunk_ids(s, NEAR, big, limit=20))
    assert got_big <= big_chunk_ids
    assert got_big.isdisjoint(small_chunk_ids), "big tenant retrieval leaked small tenant chunks"
