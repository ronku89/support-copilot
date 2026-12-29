# AI Support Copilot — Progress

## Project

Multi-tenant AI customer support backend.

Core capabilities:
- Grounded policy question answering with citations
- Hybrid retrieval and reranking
- Order lookup and refund workflows
- Human approval for refunds
- Tenant isolation and authentication
- Guardrails and PII protection
- Redis caching and rate limiting
- Observability and evaluation
- Automated tests and CI

## Technology Stack

FastAPI, Python 3.13, Pydantic, PostgreSQL, pgvector, SQLAlchemy,
Alembic, Redis, Gemini, LangGraph, FlashRank, Ragas, Langfuse,
Pytest, Docker Compose, GitHub Actions.

## Completed

### Foundation
- Repository and virtual environment
- Project requirements and architecture
- PostgreSQL and Redis through Docker Compose
- SQLAlchemy models and Alembic migrations
- PostgreSQL Row-Level Security
- Multi-tenant database isolation

### RAG
- Document chunking and ingestion
- Gemini embeddings (768 dimensions)
- Vector and keyword retrieval
- Reciprocal Rank Fusion
- FlashRank reranking
- Gemini structured answer generation
- Citation validation and unknown-answer fallback

### Agent and workflows
- LangGraph support agent
- Order lookup tool
- Refund request tool
- Human approval using LangGraph interrupts
- Persistent PostgreSQL checkpoints
- Refund workflow resume through API

### Security and infrastructure
- JWT authentication and role-based access
- Tenant-aware database access
- Prompt-injection guardrails
- PII masking
- Redis rate limiting
- Tenant-aware answer caching
- Langfuse observability integration

### Quality and CI
- Retrieval evaluation script
- Ragas evaluation script
- Automated pytest suite
- GitHub Actions CI workflow
- Database migration and seed steps in CI
- Full local test suite: 68 passed (2026-12-29)
- GitHub Actions: previously succeeded; not rerun after latest changes

## Latest Verified Git State

- Branch: main
- Commit: d02b023
- Commit message: fix: provision LangGraph checkpoints and mock RAG tests
- Remote: https://github.com/ronku89/support-copilot

## Current Status

Core backend implementation and automated CI are working.
Latest local test result: 68 passed (2026-12-29).
Last recorded GitHub Actions result: succeeded before latest changes; rerun pending.

## Pending Work

1. Review and improve project documentation.
2. Verify clean setup from a fresh clone.
3. Complete deployment using an appropriate free-tier option.
4. Run and document evaluation results.
5. Prepare a reproducible end-to-end demo.
6. Finalize portfolio presentation.

## Important Decisions

- Python 3.13: retain the installed version.
- Gemini free tier: avoid paid API dependencies without prior approval.
- PostgreSQL + pgvector: primary persistence and retrieval layer.
- Redis: cache and rate limiting.
- Modular monolith: retain current architecture.
- Synthetic data only: do not use real customer information.

## Working Rules

- Keep the existing technology stack unless a change is discussed first.
- Prefer direct implementation steps and concise explanations.
- Validate changes before committing.
- After milestones: inspect Git status, review diff, run tests, commit and verify push.
- Do not claim deployment or production readiness until verified.
