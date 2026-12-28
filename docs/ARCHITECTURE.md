# Architecture

## Flow
Client -> FastAPI (auth, rate limit) -> input guardrails -> LangGraph agent
  agent -> RAG tool    -> PostgreSQL + pgvector (hybrid search, rerank)
  agent -> order tool  -> PostgreSQL
  agent -> refund tool -> pause (checkpoint) -> human approval -> resume
-> output guardrails -> response

Redis: rate limit + cache.  Langfuse: traces, cost, latency.

## Decisions
- One app (modular monolith): simple to build and deploy for one person
- One database, tenant_id on every table + PostgreSQL row level security
- tenant_id comes from the login token, never from user text or the LLM
- LLM: Gemini free tier (Flash-Lite); model name kept in config
- Embeddings: Gemini embedding model, 768 dimensions
- Only fake data (free tier prompts may be used by Google)
