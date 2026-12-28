# Database design

## Tables (all ids are UUID, all tables have created_at)
tenants          : id, name, slug (unique)
users            : id, tenant_id, email, password_hash, role
                   unique (tenant_id, email)
orders           : id, tenant_id, customer_id, order_number, status, amount
                   unique (tenant_id, order_number)
documents        : id, tenant_id, title, content_hash, status
chunks           : id, tenant_id, document_id, chunk_index, page,
                   content, embedding vector(768), search_vector tsvector
conversations    : id, tenant_id, user_id
messages         : id, tenant_id, conversation_id, role, content, citations
refund_requests  : id, tenant_id, order_id, requested_by, amount, reason,
                   status (pending/approved/rejected), reviewed_by, reviewed_at
audit_logs       : id, tenant_id, user_id, action, details

LangGraph creates its own checkpoint tables.

## Rules
- Every table except tenants has tenant_id and row level security
- Child rows use composite foreign keys (tenant_id, parent_id)
- App connects as a normal DB user, not owner or superuser
- Money is NUMERIC(10,2), never float
- Login takes company slug + email + password

## Indexes
- chunks.embedding: HNSW (vector search)
- chunks.search_vector: GIN (keyword search)
