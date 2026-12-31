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


## Current Git State (verified 2026-12-31, after CI fix)

- Branch: `main`
- HEAD: `761a5d8` (test: mock rewrite_question in multi-turn chat tests)
- `origin/main`: same as HEAD
- Working tree: clean
- Migrations: `alembic heads` → 0011 (head)
- CI: GitHub Actions CI #23 (commit 761a5d8) — Success (2m 47s)

## Latest Verified Test Results (2026-12-31)

- Local `python -m pytest -q` (before mock fix) → 243 passed (423.95s)
- Local `python -m pytest tests/test_chat_api.py -q` (after mock fix) → 23 passed
- CI #23 (`GEMINI_API_KEY=""`, Linux runner) → Success; 8 previously-failing
  multi-turn chat tests now pass because they mock
  `app.agent.graph.rewrite_question` to identity
- `ruff check .` → All checks passed

Note: local tests are slow (~2.5min for test_chat_api.py) due to Windows
Docker Desktop port-forward latency (~1s Redis, ~2s Postgres per connection).
CI Linux runner is native and unaffected. This is environmental, not code.
- `python -m pytest -q` → 243 passed (404.86s)  # after security hardening Phase 1-4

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
- Automated pytest suite (243 tests)
- GitHub Actions CI workflow
- Database migration and seed steps in CI
- Ruff clean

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
6. Production readiness (deployment, secrets, health checks, monitoring).
7. Reproducible end-to-end demo and portfolio presentation.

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
