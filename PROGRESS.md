# AI Support Copilot — Progress

## Project

Multi-tenant AI customer support backend (modular monolith).

Core capabilities:
- Grounded policy question answering with citations
- Hybrid retrieval (vector + keyword) with RRF and FlashRank reranking
- Order lookup, shipment tracking and refund workflows
- Support case management (REST API + conversational creation)
- Multi-turn conversation state with pending-intent tracking
- Human approval for refunds (LangGraph interrupts)
- Tenant isolation (PostgreSQL RLS + application filters) and RBAC
- Guardrails: PII redaction, prompt-injection detection
- Redis rate limiting and tenant-aware answer caching
- Observability: request IDs, structured logs, Langfuse tracing
- Automated tests, Ruff, GitHub Actions CI

## Technology Stack

FastAPI, Python 3.13, Pydantic, PostgreSQL 17 + pgvector, SQLAlchemy,
Alembic, Redis 8, Gemini (google-genai), LangGraph with Postgres
checkpoints, FlashRank, Langfuse, Ragas (dev-only), Pytest, Ruff,
Docker Compose, GitHub Actions.


## Current Git State (as of 2026-12-31, wip/large-seed)

- Branch: `wip/large-seed` (uncommitted changes; main at `6a1b922`)
- Migrations: 0014 (head) — 0012 products catalog, 0013 users.customer_type,
  0014 documents.visibility
- CI: not run on this branch yet (main CI #27 green at 6a1b922)

## Latest Verified Results

- Targeted: `tests/test_answer.py` 20 passed; `tests/test_rag_security.py`
  + `tests/test_redis.py` 21 passed; `ruff check app tests` clean
- Small seed: `python -m app.db.seed --profile small --reset` OK
- Ingest: 40 policy files uploaded (28 public, 12 internal), no 429
- Full suite: pending run before commit

## Completed

### Foundation
- Repository and virtual environment
- PostgreSQL and Redis through Docker Compose
- SQLAlchemy models and Alembic migrations (12 migrations, up to date)
- PostgreSQL Row-Level Security, tenant session helper, composite FKs
- Multi-tenant database isolation

### RAG
- Document ingestion (.pdf/.txt/.md), chunking, PII redaction pre-embedding
- Gemini embeddings (768 dimensions)
- Vector + keyword retrieval, Reciprocal Rank Fusion
- FlashRank reranking
- Gemini structured answer generation with citations
- Citation validation and unknown-answer fallback
- Tenant-scoped filters in vector search, keyword SQL and final selection
- Tenant policy configuration injected as authoritative source for refund
  policy questions (keyword gate; precedence communicated via prompt)
- Document upload rejects instruction-like chunks (indirect injection)

### Agent and workflows
- LangGraph support agent (intent routing: policy/order/tracking/refund/case/other)
- Tools: lookup_order, get_tracking_history, create_refund_request,
  create_support_case
- Multi-turn pending state stored as Message(role="state"), TTL 30 min,
  cancel handling, pending cleanup on completion, expired state ignored
- New-intent messages do not consume previous pending fields
- Support case creation through conversation (with optional own-order link)
- Human approval using LangGraph interrupts; persistent Postgres checkpoints
- Refund workflow resume through API

### API
- Auth (JWT, Argon2), RBAC, login rate limiting
- Orders, shipments, refunds, support cases REST APIs
- Document upload API (admin-only)
- Chat API (/chat) and policy QA (/ask)
- Conversation management API (GET /conversations, GET /conversations/{id}/messages)

### Security and infrastructure
- Tenant-aware database access (RLS + explicit filters)
- Prompt-injection guardrails (regex-based, defense in depth)
- PII masking (guardrails)
- Redis rate limiting (login, chat, /ask); fail-closed on Redis outage
- Tenant-aware answer caching with docs_version invalidation on upload
- Langfuse observability + Gemini client retry with fallback model
- Request ID middleware + structured request logging

### Quality and CI
- Retrieval evaluation script
- Ragas evaluation script (dev-only dependency)
- Automated pytest suite
- GitHub Actions CI workflow
- Database migration and seed steps in CI
- Ruff clean

### Seed + policies (wip/large-seed, uncommitted)
- Seed package refactor: `app/db/seed/` (`__init__`, `__main__`, `common`,
  `small`, `large` skeleton, `generators`, `us_data`); old `seed.py` deleted
- `python -m app.db.seed` CLI: `--profile small|large`, `--seed`,
  `--ref-date`, `--reset` (delete Asteron + reseed, one transaction),
  `--force`; role check requires SUPERUSER or BYPASSRLS
- Migration 0013: `users.customer_type` (retail/wholesale) with retail
  backfill before constraints; seed/tests set customer_type
- Migration 0014: `documents.visibility` (public/internal, default internal,
  check constraint)
- Document visibility: frontmatter `visibility: public|internal` required
  at ingest (missing/invalid = 400; frontmatter stripped before chunking);
  DB default internal (fail closed)
- Retrieval filter: vector search, keyword SQL, final selection, and cache
  key all scoped by visibility; customers see public only, staff see
  public+internal
- Cache key includes tenant + visibility_scope + docs_version + digest
- 40 detailed Asteron policy docs (28 public, 12 internal) with frontmatter
- Faker added to `requirements-runtime.txt`; one-off `seed` service in
  `compose.yaml` (profile `seed`)
- Admin upload limit raised to 60 (customer 10)
- Asteron-only: removed last Borealis reference
- `delete_asteron_data` deletion order fixed (FK-safe)

## Security Hardening (Phase 1-4)

Findings addressed (see security audit register):
- S-01: RLS `WITH CHECK` added to 8 core tables (migration 0011) — defensive
- S-02: JWT `iss`/`aud` claim validation + tests
- S-06: Tool output PII redaction (lookup_order, get_tracking_history)
- S-07: US PII patterns (SSN, US phone) added
- S-10: MIME type validation + filename sanitization (path traversal/XSS)
- S-11: PDF page limit (50) + extracted char limit (500k)
- S-12: Document upload rate limit (10/min per admin)
- S-13: Security headers (X-Content-Type-Options, X-Frame-Options, Referrer-Policy, Permissions-Policy)
- S-14: `/ready` no longer exposes component details
- S-15: `tenants` RLS — accepted risk (login flow requires tenant lookup)

Re-classified / no-change:
- S-01 (original High → Low): PG default WITH CHECK = USING already protected
- S-04: checkpoint set_config(..., false) correct for autocommit + fresh connection per request
- S-16: password runtime from env, not hardcoded in migration

Documented limitations:
- S-08: regex-based injection detection is bypassable (paraphrase/homoglyph)
- S-09: rewrite_question output untrusted (tools enforce auth independently)
- S-05: HNSW post-filtering edge case (small tenants)
- Cache invalidation on tenant policy change (no current API)

New: tests/test_security_adversarial.py (26 tests), plus regression tests per fix.
Total tests: 243 passed.

## Known Limitations / Notes

- Refund window number is enforced deterministically post-generation
  (mismatch -> UNKNOWN). Other policy clauses (e.g. eligibility exceptions)
  still rely on prompt-based precedence, not full deterministic enforcement.
- Injection detection is regex-based; paraphrased or encoded attacks can
  bypass it. Real authorization is enforced in Python services/tools.
- Cache invalidation is tied to document uploads; changes to tenant
  policy configuration (e.g. refund_window_days) are not invalidated.
- Test named `test_dedupe_does_not_cross_customer_or_tenant` only verifies
  cross-customer dedup, not cross-tenant.

## Pending Work

1. Cache invalidation for tenant policy configuration changes.
2. Deterministic enforcement for remaining policy clauses (beyond window number).
3. Stronger prompt-injection defense (beyond regex).
4. Expand evaluation framework (RAG, agent, security, business correctness).
5. Document management improvements (versioning, deletion, re-ingestion).
6. Large seed profile (`large.py` currently raises NotImplementedError).
7. Production readiness (deployment, secrets, health checks, monitoring).
8. Reproducible end-to-end demo and portfolio presentation.

## Important Decisions

- Python 3.13: retain the installed version.
- Gemini free tier: avoid paid API dependencies without prior approval.
- PostgreSQL + pgvector: primary persistence and retrieval layer.
- Redis: cache and rate limiting.
- Modular monolith: retain current architecture.
- Synthetic data only: do not use real customer information.

## Working Rules

- Keep the existing technology stack unless a change is discussed first.
- Do not commit/push/merge/rebase/reset without explicit approval.
- Validate changes before committing (targeted tests, Ruff, full suite).
- Do not claim deployment or production readiness until verified.
