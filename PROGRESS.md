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

- Full-scale integration suite: 252 passed in 407.51s (2026-12-31).
- Authentication regression tests: 10 passed in 6.84s.
- Large-seed admin email corrected to canonical `admin@asteron.com`.
- Ruff: `ruff check app tests migrations` - clean.
- `git diff --check` - clean.
- Alembic migration head: 0014
- Full-scale Asteron seed: successful on dedicated `copilot_fullscale`
- Post-seed database verification: all 16 seeded table counts match
- Consistency checks: all passed; no duplicate inventory pairs or invalid
  inventory references
- Original `copilot` and existing `copilot_benchmark` databases preserved
- CI on current branch: not yet run


## Completed

### Foundation
- Repository and virtual environment
- PostgreSQL and Redis through Docker Compose
- SQLAlchemy models and Alembic migrations (head 0014, up to date)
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
At the time of this security-hardening milestone, the suite had 243 passing tests.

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
6. Validate full-scale data through application-level API and workflow tests.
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

## Full-scale seed milestone (2026-12-31)

- Implemented and executed the `large` seed profile at scale 1.0.
- Target: dedicated PostgreSQL database `copilot_fullscale`.
- Migration version: 0014.
- Tenant created: Asteron (`asteron`).
- Seed completed successfully without `--reset`.
- Post-commit verification confirmed the following row counts:

| Entity | Records |
|---|---:|
| Users | 10,060 |
| Categories | 26 |
| Brands | 63 |
| Locations | 126 |
| Products | 5,000 |
| Inventory | 100,000 |
| Orders | 50,000 |
| Order items | 125,000 |
| Shipments | 40,000 |
| Shipment items | 40,000 |
| Shipment events | 180,000 |
| Payments | 52,000 |
| Refund requests | 4,000 |
| Support cases | 6,000 |
| Case messages | 25,000 |
| Audit logs | 20,000 |

- Consistency checks passed: order totals match order items; refunds and
  shipments do not exceed orders; inventory has no duplicate pairs or
  invalid references.
- Order total verified: USD 22,907,299.01.
- Dataset is generated synthetic Asteron data, not imported real-client data.
- The 40 policy documents (28 public, 12 internal) are a separate ingestion
  milestone and are not included in the seed counts.
- `copilot` and `copilot_benchmark` were not modified by this full-scale seed.

- Large-seed admin account alignment: first deterministic admin now uses
  `admin@asteron.com`; the existing full-scale admin record was updated
  in place, preserving its UUID, role, and password hash.
- Full integration suite rerun against `copilot_fullscale` with isolated
  Redis DB 15: 252 passed in 407.51s.
- Targeted authentication tests: 10 passed in 6.84s.
- Ruff and `git diff --check`: clean.

---

## Asteron Product Scope and Baseline Backend Audit (2027-01-01)

### Approved product scope

The project now includes two frontend applications sharing one backend:

1. **Asteron Customer Support Portal**
   - Customer login and account lifecycle.
   - AI support chat, own-order lookup and shipment tracking.
   - Refund requests and refund-status tracking.
   - Support case creation, replies and history.
   - Not an e-commerce storefront: no cart, checkout or product purchasing.

2. **Asteron Employee Workspace**
   - Support agents: case/conversation queues, customer/order context,
     AI-assisted replies, citations and case management.
   - Support leads: escalations, refund approvals, team workload and oversight.
   - Admins: users/roles, knowledge documents, settings and analytics.

Both experiences use the same Asteron backend and tenant data, with
separate authentication/session experiences and role-appropriate access.

Asteron remains the only active demo/client tenant. It is a fictional
US retailer/wholesaler, owns its inventory, operates online and physical
stores, and has a 7-day refund window.

### Backend audit — verified baseline findings (2027-01-01)

#### P1 — Product-blocking or major workflow gaps

1. **Customer case conversations**
   - Customer APIs support case create/list/detail.
   - Staff APIs support case workspace and message read/write.
   - No customer-facing case-message read/reply endpoint was found.
   - Customer case detail does not expose a message thread.
   - Required: customer-owned message read/reply APIs; enforce ownership,
     force customer messages to be public, and never expose internal notes.

2. **Customer refund tracking**
   - Refund requests can be initiated through the AI chat workflow.
   - Refund decisions are handled by authorized staff with approval limits.
   - No customer-facing refund history/detail/status endpoint was found.
   - Required: customer-owned refund list/detail/status APIs.

3. **Employee conversation inbox**
   - Conversation list and message routes filter by `Conversation.user_id`.
   - Employees therefore see only conversations owned by their own user ID.
   - No tenant-wide support conversation queue or assignment workflow was found.
   - Required: define customer conversation routing/assignment and staff queue
     APIs before implementing a shared inbox.

4. **Support lead workflow**
   - Case staff dependency currently permits `support_agent` and `admin`,
     but excludes `support_lead`.
   - Support tools and conversation APIs also exclude `support_lead`.
   - Refund approval explicitly permits `support_agent` and `support_lead`;
     tests verify agent amount limits, lead higher-limit approval and admin
     exclusion.
   - Required: define lead-specific case, escalation and team-oversight
     permissions. Do not automatically grant admin privileges or alter
     refund approval policy.

5. **Customer account lifecycle**
   - Auth router exposes login and `/me`; no registration or password-reset
     endpoints were found.
   - Seed data includes customer accounts, but this does not provide a
     customer onboarding/recovery workflow.
   - Required: decide the intended provisioning model and implement the
     necessary registration/invitation and recovery flow.

6. **Employee customer/order workspace**
   - Customer order APIs are customer-scoped.
   - Staff can access order information through support tools and case
     workspace context.
   - No dedicated staff customer directory/profile or order-management
     API surface was found.
   - Required: add only the read/search capabilities needed by the
     employee workspace, with tenant and role enforcement.

#### P2 — Important workspace and operational gaps

7. **Knowledge Base management**
   - Admin-only document upload exists.
   - No document list/detail/delete/archive/visibility-update/re-index
     endpoints were found.
   - Document model stores title, content hash, status and visibility.
   - PDF upload defaults to internal visibility; TXT/MD require
     `visibility: public|internal` frontmatter.
   - Required: document lifecycle APIs and safe cache invalidation.

8. **Access Control**
   - User model supports customer, support_agent, support_lead and admin.
   - No user/role management API surface was found.
   - Required: admin-authorized user listing, provisioning, role changes
     and account lifecycle controls, with audit logging.

9. **Business analytics**
   - No business analytics/usage dashboard API was found.
   - AuditLog model exists, and refund workflows write audit records.
   - Existing audit storage does not itself provide analytics aggregation.
   - Required: define useful operational KPIs and expose tenant-scoped,
     role-authorized aggregates.

10. **System health and monitoring**
    - `/health` and `/ready` provide liveness/readiness checks.
    - `app/observability.py` wraps Gemini generation calls in Langfuse
      generation observations and records input/output token usage.
    - Retry logic attempts the primary model twice before fallback.
    - No complete business metrics, operational alerting or employee-facing
      monitoring API was found.
    - Required: add monitoring capabilities only after defining the
      metrics and operational requirements.

11. **Staff internal knowledge retrieval**
    - `/ask` explicitly supplies a role-dependent visibility scope.
    - The LangGraph policy node calls `cached_answer` without a scope,
      so it uses the default public-only scope.
    - This does not demonstrate an internal-document leak; it means staff
      using `/chat` may not retrieve internal documents.
    - Required: pass an authorized visibility scope through the chat
      policy path and add customer/staff regression tests.

#### P3 — Cleanup and further hardening

12. Document upload rate-limit code contains a non-admin branch, but the
    route dependency is admin-only, making that branch unreachable.

13. Existing cache invalidation is tied to document uploads. Tenant policy
    configuration changes have no corresponding management API or
    invalidation workflow.

14. Existing policy enforcement deterministically validates the refund
    window number, while other policy clauses still rely on prompt-based
    precedence. Preserve this as a known limitation until further
    deterministic rules and tests are designed.

### Security and architecture assessment

- Inspected tenant data access uses transaction-local `app.tenant_id`,
  RLS and application-level tenant filters.
- Composite tenant foreign keys are used across relevant models.
- Customer order and shipment lookups enforce ownership.
- Refund creation checks ownership, delivery status, refund window and
  duplicate pending/approved requests.
- Refund decisions enforce reviewer role, self-review prevention and
  agent amount limits.
- Customer RAG retrieval is visibility-scoped to public documents.
- No confirmed cross-tenant data disclosure or critical authorization
  bypass was established in the inspected paths.
- This is an evidence-based source audit, not a penetration test or
  production security certification.

### Audit sequencing decision

Do not start implementing individual gaps before agreeing on the target
API contracts and role matrix.

Recommended order:
1. Finalize customer and employee role/permission matrix.
2. Design customer case messaging, refund tracking and account lifecycle.
3. Design employee conversation routing, case queues and lead escalation.
4. Design customer/order access and admin knowledge/access-control APIs.
5. Define analytics and monitoring requirements.
6. Implement backend changes with regression tests, then connect frontend
   screens to verified API contracts.

No backend source code changes were made as part of this audit entry.

---

## Approved Product Architecture Decisions (2027-01-01)

Status: APPROVED — LOCKED. Full authoritative decision record is in
PROJECT_HANDOVER.md, section Q. Do not deviate without user approval.

Approved direction:
- Two apps, one backend: support-only Customer Portal and role-based
  Employee Workspace.
- Customer Portal: Dashboard, AI Support Chat, My Orders, My Support
  Cases, My Refunds, My Account. No e-commerce or purchasing.
- Roles: customer, support_agent, support_lead, admin. Lead is not admin;
  Admin cannot approve refunds.
- Customer onboarding is invitation-only, Admin-only, email-delivered,
  48-hour expiry, single-use hashed tokens, resend invalidates old token.
- Invitations link existing customer records. One customer may have
  multiple independent login accounts. Account states active/disabled;
  invitation states pending/accepted/expired/revoked.
- Tenant-unique email; account disablement blocks existing sessions;
  verified-email password reset; Argon2 and rate limiting preserved.
- Staff customer directory is read-only for Agent/Lead; full management
  is Admin-only.
- Cases: unassigned queue, manual assignment default, Lead/Admin assign
  and reassign, Agent escalates. Six statuses and public/internal message
  separation. Internal notes never customer-visible.
- Refund rules preserved: 7-day window, delivered order, duplicate
  pending/approved prevention, Agent configured limit, Lead higher limit,
  self-review prohibited, Admin excluded. Customer refund tracking added.
- Knowledge Base lifecycle Admin-only; Agent/Lead read public/internal;
  customer retrieval public-only.
- AI conversations and cases remain separate but linkable. Preserve
  LangGraph. Staff drafts require review before customer send.
- Customer owns own order/shipment access; staff gets read-only
  tenant-scoped support lookup. No order changes/cancellations.
- Analytics and monitoring are role-scoped; Langfuse preserved.
- Tenant configuration Admin-only, team operational settings Lead-only,
  personal preferences Agent-level. Never expose secrets.

Implementation rules:
- Inspect actual source before assuming a proposed schema/API exists.
- Preserve all uncommitted work, RLS, tenant isolation, ownership checks,
  security and existing refund rules.
- No duplicate implementation, destructive Git operation or commit
  without explicit approval.
- Backend contracts first, frontend integration afterward.
- Full approved requirements and proposed API contracts are documented
  in PROJECT_HANDOVER.md section Q.

Current milestone (2027-01-02): approved architecture has progressed
into backend implementation. Customer identity and ownership changes,
case workspace services, Lead case access and related regression tests
are implemented in source. Migration 0017 and the full regression suite
have been validated on isolated databases. Continue with the cumulative
requirement coverage matrix, remaining API gaps, frontend integration
and verification. See the Customer Identity validation update below.

---

## Customer Identity and Support Operations Implementation ? Initial Snapshot (2027-01-02)

### Implemented in source ? not yet database-validated

- Added Customer business identity linkage to customer login Users.
- Updated customer ownership paths for Orders, Shipments, Support Cases,
  Conversations and customer chat history.
- Conversations now distinguish Customer ownership from the User who
  created the conversation.
- Added staff case workspace and case messaging service modules.
- Expanded case operations access to Support Leads while preserving
  role restrictions on assignment.
- Added Lead API regression coverage for case access, internal messages
  and invalid customer assignment.
- Updated small and large seed source to use Customer ownership while
  retaining User IDs for actor/audit references.
- Added migration 0017 for Customer-based ownership and composite
  Case-to-Order ownership integrity.
- Added/updated migrations 0015 and 0016 in source. Both databases were
  previously verified at revision 0016.

### Verified static checks

- Python compileall: passed.
- Ruff across app, tests and migrations: passed.
- git diff --check: no whitespace errors. Git reports LF/CRLF
  conversion warnings only.
- Test collection using `python -m pytest --collect-only -q`:
  256 tests collected.
- `pytest` launcher initially failed to import `app`; the module
  invocation succeeded. Use `python -m pytest` for subsequent runs.
- UTF-8 BOM was removed from the inspected affected source/test files.

### Database and integration-test status

- Migration 0017 has NOT been applied to either database.
- No database reset, reseed or migration write was performed during
  this implementation milestone.
- `copilot` has 5 pre-existing SupportCase/Order Customer ownership
  mismatches. Migration preflight intentionally blocks these records.
- `copilot_fullscale` preflight reported zero such mismatches.
- The 5 inconsistent legacy cases have not been reassigned, detached
  from orders or deleted.
- Integration tests have not been run against the changed schema.
  Existing databases remain at revision 0016.

### Pending decisions and next steps

1. Decide how to preserve and resolve the 5 legacy case/order mismatches
   in `copilot`; do not silently alter their ownership or messages.
2. Agree on an isolated test-database strategy and explicitly approve
   any database creation or migration application.
3. Validate migration 0017 and ORM/schema alignment before integration
   tests.
4. Run targeted Lead/case tests and then the full regression suite
   against an approved database.
5. Review the complete uncommitted diff and update this record with
   actual test outcomes.

All changes remain uncommitted. Preserve the existing working tree.
### Validation Update (2027-01-02)

This update supersedes the initial database/test status above.

**Migration and database verification**
- Migration 0017 was successfully applied to the isolated
  `copilot_migration_test` database.
- A separate `copilot_test_suite` database was restored from the
  validated 0017 snapshot. Its 28-table row counts matched the source.
- Both isolated databases are at migration revision 0017.
- Original `copilot` and `copilot_fullscale` databases remain at
  revision 0016 and were not modified during this validation.
- `copilot` still has five pre-existing SupportCase/Order Customer
  ownership mismatches. Migration 0017 must not be applied there until
  the data-resolution policy is approved.
- No reset or reseed of the original databases was performed.

**Regression verification**
- Focused tests: 112 passed in 269.23s.
- Complete test suite: 256 passed in 427.77s, using
  `copilot_test_suite` and Redis DB 15.
- Python compileall: passed.
- Ruff across app, tests and migrations: passed.
- `git diff --check`: passed; only Git LF/CRLF conversion warnings
  were reported.
- Test collection: 256 tests.
- CI has not yet been independently verified.

**Identity and workflow corrections validated**
- Customer identity is propagated from authenticated chat state into
  LangGraph support-tool execution.
- Customer identity is distinct from login User identity.
- Refund-limit fixtures now create Customer records and reference
  Customer IDs from Orders while retaining User IDs for actors.
- Staff test doubles correctly use nullable Customer identity.
- Customer deduplication test creates and cleans up its Customer record.

**Remaining work**
1. Resolve the five legacy ownership mismatches in `copilot` through an
   explicitly approved data policy; preserve case history and actors.
2. Continue the cumulative P1/P2/P3 backend audit. Do not mark a gap
   resolved solely because related service code exists; verify API
   contracts, role restrictions and regression coverage.
3. Complete invitation lifecycle, password recovery and customer
   account lifecycle workflows.
4. Continue customer refund history/status, staff conversation inbox,
   knowledge-base lifecycle, user/role administration, analytics and
   monitoring work as required by the approved architecture.
5. Review frontend implementation against verified backend contracts.
6. Run frontend checks and CI; deployment readiness remains unverified.

All changes remain uncommitted. Original databases remain protected.


### Case Assignment Authorization Update (2027-01-02)

**Verified permission correction**
- Support Agents can update case status and priority but cannot assign or unassign cases.
- Assignment changes are restricted to Support Leads and Admins.
- Agent assignment and unassignment attempts return HTTP 403.
- Lead assignment and unassignment succeed.
- Assigning a customer account as an assignee returns HTTP 400.
- The API maps `CasePermissionError` to HTTP 403.
- Omitted `assigned_to` remains distinct from explicitly passing `assigned_to: null`.

**Validation**
- Focused case service/API tests: 6 passed in 23.84s.
- Complete regression suite: 256 passed in 416.11s.
- Ruff: passed.
- Python compileall: passed.
- `git diff --check`: passed; LF/CRLF conversion warnings only.
- Tests used `copilot_test_suite` and Redis DB 15.

This update supersedes the earlier full-suite timing of 427.77s as the latest regression result. No original database was modified. No migration, commit or push was performed.

### Customer Case Messaging Update (2027-01-02)

**Implemented and verified**
- Added customer GET and POST endpoints at `/cases/{case_id}/messages`.
- Customer access is scoped by tenant and Customer ownership.
- Customers see public messages only; internal staff notes remain hidden.
- Replies use the authenticated User ID and customer role.
- Customer messages are always non-internal.
- Extra fields such as `is_internal` are rejected with HTTP 422.
- Linked accounts of the same Customer share case conversations.
- Other Customers receive HTTP 404.
- Existing staff messaging remains intact.
- No migration or schema change was required.

**Regression evidence**
- Focused API test: 1 passed in 9.73s.
- Focused case tests: 6 passed in 24.18s.
- Full suite: 256 passed in 394.09s.
- Compileall and Ruff passed.
- `git diff --check`: no whitespace errors; line-ending warnings only.
- Test database: `copilot_test_suite`; Redis DB 15.

No original database was modified. No migration, commit or push was performed.

### R9. Backend Progress and CI Update (2027-01-02)

**Backend milestones**
- Support Lead/Admin-only case assignment authorization is implemented and tested.
- Customer case messaging GET/POST endpoints are implemented with tenant and Customer ownership checks.
- Customer messages expose public messages only; internal staff notes remain private.
- Linked accounts belonging to the same Customer share case conversations.
- Existing staff messaging behavior remains intact.
- No schema migration was required for these case workflow updates.

**Latest regression evidence**
- Full test suite: 256 passed in 394.09s.
- Focused customer messaging API test: 1 passed.
- Focused case authorization tests: 6 passed.
- Ruff and Python compileall passed.
- Tests used the isolated `copilot_test_suite` database and Redis DB 15.
- Original `copilot` and `copilot_fullscale` databases were not modified.

**Backend CI workflow**
- `.github/workflows/ci.yml` is configured for backend CI.
- Triggers: pushes to branches and pull requests targeting `main`.
- Services: PostgreSQL 17 with pgvector and Redis 8.
- Checks: Python 3.13 setup, dependency installation, Ruff, pip-audit, Alembic migrations, small seed, full pytest suite and Docker image build.
- Workflow update is included in local commit `2702ec1`.
- Previous GitHub Actions runs on remote commit `e244596` and earlier PR commits succeeded.
- The latest local commit `2702ec1` has not yet been pushed; therefore, its GitHub Actions result is pending. Do not describe the latest local workflow as GitHub-verified.

**Repository and continuation status**
- Branch: `wip/large-seed`.
- PR #4 remains open and unmerged.
- Local branch is one commit ahead of the remote branch.
- Do not push without explicit approval.
- The five legacy ownership mismatches in the original `copilot` database remain unresolved. Do not migrate or alter that database without explicit approval.
- Continue backend work against the approved architecture and preserve existing database protections.
- Frontend work is outside the scope of this backend progress update.

This R9 section supersedes earlier statements that the current backend changes are uncommitted or that the local CI workflow has not been configured. Historical validation results above remain as recorded.
