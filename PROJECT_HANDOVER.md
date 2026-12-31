# AI Support Copilot — Project Handover

Complete A-Z handover so a new AI assistant can continue this project
without the old conversation. Verify everything against the actual repo.

## A. WHY — Business purpose

A multi-tenant AI customer support backend. Companies ("tenants") share one
application while their data is isolated. Customers chat with an AI assistant
that answers policy questions (grounded in company documents), looks up their
own orders and shipments, requests refunds (human approval required), and
opens support cases. Support agents and admins review refunds and manage cases.

Business problems solved:
- Deflect routine "where is my order / what is your refund policy" contacts.
- Grounded policy answers with citations (no hallucinated policy details).
- Sensitive actions (refunds) go through human approval; AI never approves.
- Everything tenant-isolated and auditable (enterprise requirement).

Users and roles (DB CHECK + code enforced):
- customer      -> own orders/shipments/cases, refund requests, chat.
-
support_agent -> approve/reject refunds, view/update cases in own tenant.
- admin         -> tenant-wide access, document ingestion, case management.

Seed data models a traditional US retailer/wholesaler ("Asteron") with
orders, items, shipments, tracking events and refund windows so business
rules are concrete and testable.

Out of scope: no frontend, no real payments, no live carrier integrations,
no cloud deployment yet.


## B. WHAT — Architecture

Modular monolith:
- `app/core/` — config, security, Redis client, request middleware
- `app/db/` — SQALachemy models, session, RLS helpers
- `app/rag/` — ingestion, chunking, embeddings, retrieval, rerank, answer
- `app/agent/` — LangGraph graph, tools, Postgres checkpointer
- `app/api/` — auth, orders, shipments, refunds, cases, documents, chat,
  conversations, health
- `app/guardrails.py` — PII redaction, prompt-injection detection
- `migrations/` — Alembic (head 0011)
- `tests/` — pytest suite (~243 tests)
- `scripts/` — seed and evaluation scripts

Flow: FastAPI route -> auth/RBAC -> tenant_session (RLS) -> service/agent
-> Postgres/Redis -> response. Chat invokes LangGraph; refunds pause on
LangGraph interrupt; API resume enforces authorization.

## C. HOW — Runbook

Prereqs: Windows + PowerShell, Python 3.13, Docker Desktop, `.venv`.

Start infra:
- docker compose up -d
- docker compose ps
- alembic upgrade head

Seed (small, with reset):
- python -m app.db.seed --profile small --reset

Seed via one-off container:
- docker compose --profile seed run --rm seed

Ingest policies (needs PYTHONPATH set to repo root):
- $env:PYTHONPATH = "C:\Users\ronak\projects\support-copilot"
- python scripts\ingest_policies.py

Activate venv and run tests:
- .\.venv\Scripts\Activate.ps1
- python -m pytest -q
- ruff check app tests

Local note: Windows Docker Desktop port-forward adds ~1s Redis / ~2s Postgres
latency per connection, so local suite is slow. CI (Linux) is fast. This is
environmental, not a code issue.

CI: GitHub Actions `.github/workflows/ci.yml`. Runs on push to `main` with
`GEMINI_API_KEY=""` (tests must be deterministic without a real key). Latest
verified on main: CI #27 at `6a1b922`. Current work is on `wip/large-seed`
(uncommitted) — CI not yet run there.

## D. Data model (high level)

Tenants, users (customer/support_agent/admin), orders, order_items,
shipments, shipment_items, shipment_events, refund_requests, support_cases,
documents, chunks, conversations, messages (role includes "state" for
pending multi-turn state), audit_logs, LangGraph checkpoint tables.

Isolation: composite tenant FKs, PostgreSQL RLS on core tables (migration
0011 adds WITH CHECK), `tenant_session` sets transaction-local
`app.tenant_id`. `tenants` table has no RLS (login needs tenant lookup) —
accepted risk.

Visibility: `documents.visibility` (public/internal, default internal).
Ingest requires frontmatter `visibility: public|internal`, strips it before
chunking, fails closed on missing/invalid. Retrieval (vector, keyword,
final selection) and cache key are scoped by visibility — customers see
public only, staff see public+internal.

## E. RAG pipeline

- Ingest .pdf/.txt/.md (admin-only), MIME + filename validation, PDF page
  (50) and char (500k) limits, upload rate limit.
- PII redaction before embedding; instruction-like chunks rejected.
- Gemini embeddings (768-dim), pgvector; vector + keyword retrieval; RRF;
  FlashRank rerank; structured answer with citations; citation validation;
  unknown-answer fallback.
-
Tenant policy config injected for refund questions; refund-window number
  enforced deterministically post-generation (mismatch -> UNKNOWN).



## F. Agent / graph

LangGraph intents: policy, order, tracking, refund, case, other. Tools:
lookup_order, get_tracking_history, create_refund_request,
create_support_case. Identity/tenant/role captured server-side at build
time, never from LLM output.

Multi-turn: pending state stored as Message(role="state"), TVL 30 min,
cancel words, cleanup on completion, expired state ignored. New intent does
not consume prior pending fields.

Refund approval: LangGraph interrupt + Postgres checkpointer; API resume
checks tenant, refund, user, role, self-review, already-reviewed,
`state.next == ("approval",)`.

Important: `rewrite_question` output is untrusted; tools enforce
authorization independently.

## G. API surface

- `/auth/*` — login (rate limited), JWT (iss/aud validated), Argon2.
- `/orders`, `/shipments` — customer-scoped reads.
-
`/refunds` — create (customer), decision (support_agent only; admin has no
  approval).
- `/cases` — customer + staff endpoints.
-
`/documents` — admin-only ingestion.
- `/chat` — conversational agent; `/ask` — policy QA.
-
`/conversations` — list + messages (tenant+user scoped, state excluded).
- `/health`, `/ready` — readiness hides component details.

## H. Security

Implemented and verified:
- RLS + tenant filters + composite FKs; RBAC; JWT iss/aud; Argon2; login
  rate limiting (IP+account, fail-closed); dummy-hash timing protection.
-
Tool output PII redaction; US PII patterns (SSL, US phone).
- Prompt-injection regex guardrails (defense in depth).
- MIME validation + filename sanitization; PDF page/char limits; upload
  rate limit.
-
Security headers middleware; `/ready` hides component details.
- RLS WITH CHECK (0011); tenants RLS accepted risk (login trade-off).

Known limitations (do not overclaim):
- Regex injection detection is bypassable (paraphrase/homoglyph/encoding);
  real protection is tool-level authorization.
- `rewrite_question` output untrusted (tools enforce auth independently).
- HNSW post-filtering edge case for small tenants (B-tree index added).
- Cache invalidation only on document upload; tenant policy config changes
  not invalidated (no API currently changes it).
- Deterministic enforcement covers refund window number only; other policy
  clauses remain prompt-based.
-
`tenants` table has no RLS — tenant slugs enumerable.

Secrets handling: `.env` is gitignored and must never be printed, pasted
into chat/logs/issue trackers, or committed. Rotate any key immediately on
suspected exposure.


## I. Testing

- Pytest suite (~243 tests); Ruff clean.
- `tests/test_security_adversarial.py` — 26 security regression tests.
- Chat tests are deterministic: multi-turn tests mock
  `app.agent.graph.rewrite_question` to identity, so CI runs with
  `GEMINI_API_KEY=""`.
- Evaluation: Ragas script exists (dev-only), dataset/metrics incomplete.

## J. Deployment readiness

Local Docker Compose for db (pgvector/pgvector:pg17, port 5434) and redis
redis:8-alpine, port 6380). Production compose, secrets management,
backup/recovery, monitoring/alerting, TLS/reverse proxy, load testing are
pending. Estimated deployment readiness ~40%.

## K. Completion estimate

~75% of enterprise production standard. Security ~80%, testing ~90%,
deployment readiness ~40%, evaluation framework ~25%, docs ~60%, frontend 0%
(out of scope).

## L. Immediate next steps

1. Evaluation framework: RAG (retrieval relevance, groundedness, citation
   correctness), agent (intent, tool selection, state), security
   (adversarial), business correctness — Ragas script + dataset/metrics.
2. Deployment readiness: production compose, secrets management,
   backup/recovery, monitoring/alerting, TLS/reverse proxy, load testing.
3. Optional: document versioning/deletion/re-ingestion; small demo UI.

## M. Working rules

- One milestone at a time; inspect code before changing; smallest safe change.
- Never commit/push/merge/rebase/reset/stash without explicit approval.
- Never weaken RLS, tenant filters, authorization, or business rules to make
  tests pass.
-
Never edit an already-applied migration.
- PowerShell commands, one logical block at a time.
- When a fix is needed, include the regression test in the same step.
- Never claim "all tests pass" / "production ready" / "secure" without
  actual output.

