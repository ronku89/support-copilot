# Enterprise Security & Readiness Audit

## Audit principles
- Product goal: enterprise-style, tenant-isolated customer support copilot.
- Preserve verified-good components; do not re-audit or modify them without a concrete trigger.
- Revisit an area only for a regression, new evidence, dependency/interface change, or a newly identified requirement gap.
- Never claim complete security or production certification without evidence.

## Verified baseline (2026-12-29)
- LangGraph checkpoint ownership and PostgreSQL RLS protections implemented and previously validated.
- Refund approval workflow validates tenant, requester, refund ID and pending approval state before checkpoint resume.
- Refund policy and order ownership checks are enforced in application/database logic.
- Chat input uses centralized injection checks and PII redaction.
- Rate limiting uses Redis counters; Redis failure returns 503 (fail-closed).
- Login limits are scoped by hashed IP and normalized account identity.
- RAG answer cache is tenant-scoped and version-invalidated after document changes.
- Retrieval uses vector and keyword search with reciprocal-rank fusion and reranking.

## Privacy remediation (2026-12-29)
- Refund reasons are redacted before database persistence.
- Uploaded document text is redacted before chunking, embedding and persistence.
- Generated RAG answers and citation snippets use centralized PII redaction.
- Pending refund API responses redact stored reasons as defense in depth.
- Regression tests cover refund-reason storage, uploaded document content, and answer/citation output.
- Test fixture now provides the exact other-tenant test user instead of querying a non-unique tenant name.

## Validation evidence
- Full test suite: 68 passed.
- Ruff: all checks passed.
- git diff --check: no whitespace errors; Git emitted only LF-to-CRLF informational warnings.
- Targeted Globex 30-day refund-window test: passed.
- These results validate the current local test environment; CI and deployment have not been revalidated in this audit.

## Confirmed limitations and pending work
- Regex PII redaction does not guarantee detection of every personal-data or secret format.
- Prompt-injection detection remains heuristic; uploaded documents must remain untrusted.
- Rate limiting uses fixed windows; boundary bursts and distributed abuse controls have not been benchmarked.
- No explicit tenant-level LLM cost budget or quota ledger is evidenced.
- End-to-end latency reporting and the under-8-second quality target have not been benchmarked.
- Retrieval evaluation currently uses a small six-case dataset.
- Ragas evaluation can continue after metric errors and may report partial coverage without a failing exit code.
- Chat smoke test can continue after login failures without a nonzero exit.
- /health is a static liveness response; dependency readiness is not verified.
- Fresh-clone setup, CI rerun, deployment and reproducible demo remain pending.

## Preservation rule
Do not modify verified checkpoint isolation, refund approval authorization, or other verified components without a concrete regression, new evidence, dependency/interface change, or newly identified requirement gap.
