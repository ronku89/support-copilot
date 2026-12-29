# AI Support Copilot

A multi-tenant AI customer support backend built with FastAPI, PostgreSQL, pgvector, Redis, Gemini and LangGraph.

The system helps companies automate customer support while keeping company data isolated. It answers policy questions using cited documents, retrieves order information, and manages refund requests through a human approval workflow.

**Repository:** https://github.com/ronku89/support-copilot

## Key Features

- **Multi-tenant architecture:** Multiple companies share one application with PostgreSQL Row-Level Security (RLS).
- **RAG pipeline:** Document ingestion, chunking, Gemini embeddings, hybrid vector and keyword retrieval, Reciprocal Rank Fusion (RRF), and FlashRank reranking.
- **Grounded answers:** Gemini generates structured answers with citations and an explicit fallback when information is unavailable.
- **AI support agent:** LangGraph-based workflow for routing customer requests.
- **Human-in-the-loop refunds:** Refund requests pause for support-agent approval and resume using persistent checkpoints.
- **Authentication:** JWT-based authentication with customer, support-agent and admin roles.
- **Support tools:** Order lookup and refund request management.
- **Security guardrails:** Prompt-injection checks and PII masking.
- **Redis:** Rate limiting and tenant-aware answer caching.
- **Observability:** Langfuse tracing, latency and cost monitoring.
- **Evaluation:** Retrieval evaluation and Ragas evaluation scripts.
- **Testing and CI:** Pytest suite and GitHub Actions workflow.
- **Database migrations:** Alembic-managed schema and LangGraph checkpoint tables.

## Architecture

```text
                 Customer / Support Agent / Admin
                              |
                              v
                         FastAPI API
                              |
                    Authentication / Limits
                              |
                       Input Guardrails
                              |
                              v
                       LangGraph Agent
                         /    |     \
                        /     |      \
                       v      v       v
                     RAG   Order   Refund
                      |    Tool     Tool
                      |              |
                Hybrid Search     Approval
                + Reranking          |
                      |          Checkpoint
                      |              |
                      v              v
                 PostgreSQL     Human Review
                  + pgvector         |
                                    Resume

             Redis: Cache and Rate Limiting
             Langfuse: Tracing and Monitoring
```

## Technology Stack

| Area | Technologies |
|---|---|
| Backend | Python, FastAPI, Pydantic |
| LLM | Google Gemini |
| Embeddings | Gemini Embedding Model, 768 dimensions |
| Agent | LangGraph |
| Retrieval | PostgreSQL, pgvector, hybrid search, FlashRank |
| Database | PostgreSQL, SQLAlchemy, Alembic |
| Security | JWT, PostgreSQL RLS, PII masking |
| Cache | Redis |
| Observability | Langfuse |
| Evaluation | Ragas, custom retrieval evaluation |
| Testing | Pytest |
| Infrastructure | Docker Compose |
| CI/CD | GitHub Actions |

## Project Structure

```text
support-copilot/
├── app/
│   ├── agent/
│   │   ├── graph.py
│   │   ├── checkpoint.py
│   │   └── tools/
│   ├── api/
│   │   ├── auth.py
│   │   ├── chat.py
│   │   ├── documents.py
│   │   ├── refunds.py
│   │   └── limits.py
│   ├── core/
│   │   ├── config.py
│   │   ├── redis.py
│   │   └── security.py
│   ├── db/
│   │   ├── models.py
│   │   ├── session.py
│   │   └── seed.py
│   ├── rag/
│   │   ├── chunking.py
│   │   ├── embeddings.py
│   │   ├── retrieval.py
│   │   ├── reranking.py
│   │   ├── answer.py
│   │   └── cache.py
│   ├── guardrails.py
│   ├── observability.py
│   └── main.py
├── migrations/
├── scripts/
├── tests/
├── docs/
├── compose.yaml
├── requirements.txt
└── PROGRESS.md
```

## Getting Started

### Prerequisites

- Python 3.13
- Docker Desktop with Docker Compose
- Gemini API key
- Git

### 1. Clone the repository

```bash
git clone https://github.com/ronku89/support-copilot.git
cd support-copilot
```

### 2. Create and activate virtual environment

Windows PowerShell:

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
python -m pip install -r requirements.txt
```

### 4. Configure environment variables

```powershell
Copy-Item .env.example .env
```

Update `.env` with your own values:

- PostgreSQL passwords and connection strings
- JWT secret (at least 32 characters)
- Seed password
- Gemini API key
- Optional Langfuse credentials

Never commit `.env` or expose API keys.

### 5. Start infrastructure

```powershell
docker compose up -d
```

Default local ports:

| Service | Host port |
|---|---:|
| PostgreSQL | 5434 |
| Redis | 6380 |

### 6. Apply database migrations

```powershell
alembic upgrade head
```

### 7. Start the API

```powershell
uvicorn app.main:app --reload
```

API base URL:

`http://127.0.0.1:8000`

Interactive API documentation:

`http://127.0.0.1:8000/docs`

Health endpoint:

`http://127.0.0.1:8000/health`

## Evaluation and Testing

Run the complete test suite:

```powershell
python -m pytest -v
```

Run retrieval evaluation:

```powershell
python scripts/evaluate_retrieval.py
```

Run Ragas evaluation:

```powershell
python scripts/evaluate_ragas.py
```

Evaluation scripts may require configured Gemini credentials and seeded policy documents.

## Current Test Status

- Local test suite: **68 passed (2026-12-29)**
- GitHub Actions CI: **Previously succeeded; not rerun after latest changes**
- Last previously CI-verified commit: `d02b023`

## Security Design

- Tenant identity is derived from the authenticated token, not user input or LLM output.
- PostgreSQL Row-Level Security enforces tenant-level data access.
- Customers cannot approve their own refund requests.
- Refund processing requires support-agent approval.
- Prompt injection checks and PII masking protect the support workflow.
- Secrets are supplied through environment variables.

## Design Decisions

- Modular monolith instead of microservices to keep development and deployment manageable.
- Shared PostgreSQL database with tenant-level isolation.
- Gemini free tier for LLM and embedding experiments.
- Persistent PostgreSQL checkpoints for resumable agent workflows.
- Synthetic company and customer data for development.

## Scope and Limitations

This repository currently focuses on the backend and workflow infrastructure.

- No customer-facing frontend.
- No real payment processing.
- Synthetic data rather than live company integrations.
- Cloud deployment is not yet completed.

## Roadmap

- [x] Backend foundation and database design
- [x] Authentication and tenant isolation
- [x] RAG retrieval and grounded answers
- [x] Hybrid search and reranking
- [x] LangGraph support workflow
- [x] Human approval and persistent checkpoints
- [x] Guardrails and PII protection
- [x] Redis caching and rate limiting
- [x] Langfuse and evaluation integration
- [x] Automated tests and GitHub Actions CI
- [ ] Complete deployment
- [ ] Production-style demo and documentation

---

Built as a hands-on GenAI engineering portfolio project.
