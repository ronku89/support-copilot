# support-copilot: Progress

## Project
Multi-company customer support AI (new repo, no old code): cited RAG with
hybrid search + reranking, order status tool, human approval for refunds,
auth, tenant isolation, rate limiting, caching, guardrails, PII protection,
evals, tracing, cost/latency monitoring, tests, Docker, CI/CD, deploy.

## Stack (bina pooche change nahi)
FastAPI, Pydantic, PostgreSQL + pgvector, SQLAlchemy, Alembic, Redis,
LangGraph, Ragas, Langfuse, pytest, Ruff, Docker, GitHub Actions, Cloud Run.
Free tiers only; card/paisa lage to pehle batao. Latest docs check karo.

## Plan (20 din, 4-6 hrs/day)
D1-2 setup + design | D3-5 FastAPI, DB, auth, tenant isolation
D6-9 RAG | D10 evals | D11-12 Docker, CI, first deploy
D13-15 agent + approval | D16-17 guardrails
D18 Redis + Langfuse | D19 testing + README | D20 revision

## Teaching rules
Hinglish, no fluff, code ke saath explanation, expected output + errors,
confirm ke baad next step, flaws seedha bolo, interview questions aakhir mein.

## Completed
- Repo + venv setup
- Requirements, architecture, database design
- Postgres on port 5434, models, migrations, RLS, isolation tests

## Current step
LangGraph agent + human approval. Done: reranking, /ask, order and refund tools, 25 tests.

## Decisions
- Python 3.13: already installed, alag version manage nahi karna

## Open decisions
- Deploy: Cloud Run (card required) vs Render + Neon (free)
- LLM: Gemini free tier (decided, see docs/ARCHITECTURE.md)

## Folder structure
.gitignore, PROGRESS.md, .venv/ (git mein nahi)

## Pending errors
- Docker engine band tha, hello-world verify karna hai






