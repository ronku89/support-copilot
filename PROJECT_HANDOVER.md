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

Full-scale synthetic Asteron dataset:
- Dedicated database: `copilot_fullscale` (migration head 0014).
- Seed command: `python -m app.db.seed --profile large --scale 1.0`.
- IMPORTANT: the normal `.env` DATABASE_URL points to `copilot`, not
  `copilot_fullscale`. Never run the full-scale command directly against
  the normal environment. Override DATABASE_URL only in the seed
  subprocess after explicitly targeting `copilot_fullscale`.
- Full-scale seed completed and post-commit counts verified on 2026-12-31.
- Do not use `--reset` unless deletion is explicitly intended.
- This is generated synthetic data, not real customer data.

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

Tenants, users (customer/support_agent/admin), categories, brands,
products, locations, inventory, orders, order_items, shipments,
shipment_items, shipment_events, payments, refund_requests, support_cases,
case_messages, documents, chunks, conversations, messages (role includes
"state" for pending multi-turn state), audit_logs, LangGraph checkpoint
tables.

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

- Latest full integration suite against `copilot_fullscale`: 252 passed
  in 407.51s (2026-12-31); Redis isolated on DB 15.
- Authentication regression tests: 10 passed in 6.84s.
- Large-seed admin email aligned with small-seed/test convention:
  `admin@asteron.com`; existing full-scale account updated in place.
- `ruff check app tests migrations` - clean.
- `git diff --check` - clean.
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

## N. Full-scale seed verification (2026-12-31)

Dedicated database: `copilot_fullscale`
Migration head: 0014
Tenant: Asteron (`asteron`)

Verified persisted counts:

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

All seed consistency checks passed:
- Order totals match order-item totals.
- Refunds do not exceed orders.
- Shipments do not exceed orders.
- No duplicate inventory product/location pairs.
- No invalid inventory references.

Order total: USD 22,907,299.01.

This dataset is synthetic and generated for the Asteron demo/benchmark
tenant. It does not represent a real client's imported production data.
The 40 policy documents (28 public, 12 internal) are maintained through
the separate document-ingestion workflow, not this seed profile.

The original `copilot` and existing `copilot_benchmark` databases were
preserved during this full-scale seed operation.


## O. Final full-scale integration verification (2026-12-31)

- Target database: `copilot_fullscale` (migration 0014).
- Database roles: `copilot_owner` for test setup/cleanup and
  `copilot_app` for application access.
- Redis test isolation: logical database 15; original DB 0 was not used
  by the test suite.
- Full pytest suite: 252 passed in 407.51s.
- Authentication tests: 10 passed in 6.84s.
- Root cause of the two initial authentication failures: large seed used
  generated admin emails while tests expected `admin@asteron.com`.
- Seed code now assigns the canonical email to the first deterministic
  admin; remaining four generated admin emails are unchanged.
- Existing `copilot_fullscale` admin email was updated in place.
  Its UUID, role, and password hash were preserved; no reseed was run.
- Ruff and `git diff --check` passed.
- All changes remain uncommitted. No commit or push was performed.

---

## P. Asteron Product Scope and Baseline Backend Audit (2027-01-01)

### P1. Product scope — authoritative

The current product includes two frontend experiences backed by the same
Asteron backend:

- Customer Support Portal: customer login, AI support chat, own-order and
  shipment lookup, refund request/status tracking, support cases, replies
  and history. This is not an e-commerce storefront.
- Employee Workspace: support-agent case/conversation handling, lead
  escalation and oversight, refund approvals, and admin management of
  users, documents, settings and analytics.

Customer and employee authentication/session experiences are separate.
Both use tenant-scoped backend services and role-appropriate permissions.

Asteron is the only active demo tenant. It is a fictional US retailer and
wholesaler with online and physical-store operations, owned inventory and
a 7-day refund window.

The older statement that frontend is out of scope is superseded.

### P2. Verified API surface and gaps

Existing API surface:
- Auth: `POST /auth/login`, `GET /me`
- Customer cases: `POST /cases`, `GET /cases`, `GET /cases/{case_id}`
- Staff cases: `GET /support/cases`, `PATCH /support/cases/{case_id}`,
  staff workspace and staff message read/write routes
- Chat: `POST /chat`, `POST /ask`
- Conversations: user-scoped list and message routes
- Customer orders and shipments: read routes
- Refunds: pending-review list and staff decision route
- Documents: admin-only upload
- Health: `/health`, `/ready`

Important corrections to earlier sections:
- Customer refund requests are created through the AI chat workflow/tool;
  there is no direct customer refund-create route in the refunds router.
- Refund decisions permit support_agent and support_lead, with the
  configured agent amount limit; admin is not an approver.
- Case staff routes currently permit support_agent/admin, not support_lead.
- Conversation APIs are user-scoped, not a tenant-wide staff inbox.
- `/health` and `/ready` are not a full operational monitoring API.
- Customer order/shipment routes are ownership-scoped.

### P3. Baseline backend audit findings (2027-01-01)

The following findings record the source-audit baseline at that date.
They are historical findings, not a claim that every item remains
unimplemented today. Check current routes, services, models, migrations
and tests before treating an item as an open gap or resolved capability.

P1:
- Customer case-message read/reply endpoints are missing.
- Customer refund history/status endpoints are missing.
- Tenant-wide employee conversation inbox and assignment/routing are missing.
- Support lead case/escalation/team permissions are incomplete.
- Customer registration/account recovery workflow is missing.
- Dedicated staff customer/order workspace APIs are missing.

P2:
- Knowledge Base has upload but no document lifecycle management APIs.
- Access Control has no user/role management APIs.
- No business analytics API was found.
- Current health/readiness and LLM generation tracing do not provide
  complete operational monitoring.
- LangGraph policy chat defaults to public-only document visibility,
  unlike `/ask` which passes role-dependent visibility.

P3:
- Unreachable non-admin document upload rate-limit branch.
- Tenant policy changes do not currently have a management/invalidation
  workflow.
- Existing deterministic policy enforcement covers the refund-window
  number; other clauses still rely on prompt precedence.

### P4. Role and security notes

Current database roles are customer, support_agent, support_lead and admin.
Do not collapse support_lead into admin. Lead permissions should be
explicitly designed for escalation, case oversight and team workload,
while retaining the existing refund approval policy.

Inspected tenant access uses RLS, transaction-local tenant context,
application filters and composite tenant foreign keys. Customer order and
shipment ownership checks and refund decision constraints were verified
in the inspected routes/services/tests.

No confirmed critical cross-tenant disclosure or authorization bypass
was established during this source review. This is not a penetration test
or a production security certification.

### P5. Recommended implementation sequence

1. Agree the role/permission matrix and endpoint contracts.
2. Implement customer case messaging and refund status/history.
3. Decide customer provisioning and recovery workflow.
4. Design employee conversation routing, assignment and lead escalation.
5. Add staff customer/order APIs and admin document/user management.
6. Define analytics and monitoring metrics/APIs.
7. Add regression tests for every permission and tenant boundary.
8. Integrate frontend screens against verified contracts.

Do not implement the above gaps until the audit priorities and API designs
are agreed. Preserve all existing uncommitted work. No commits, pushes,
resets or reseeds without explicit approval.

### P6. Observability implementation evidence

`app/observability.py`:
- Creates the Gemini client with a 30-second timeout.
- Wraps generation calls in Langfuse generation observations.
- Records prompt and candidate token counts when usage metadata exists.
- Retries retryable API errors (429, 500, 503) and then uses the
  configured fallback model.
- Does not by itself implement business analytics, a complete operational
  metrics API or alerting.

`AuditLog` stores tenant-scoped user/action/details records. Its existence
does not imply that a complete audit viewer or analytics API exists.

---

## Q. Authoritative Product Architecture Decisions (2027-01-01)

**Status: APPROVED — LOCKED PRODUCT DIRECTION**

This section records decisions approved by the product owner. It
supersedes conflicting earlier recommendations or assumptions.
Do not silently change these decisions or implement adjacent features
without discussing the change and obtaining approval.

### Q1. Product scope

Two frontend experiences, one shared FastAPI backend:

1. Asteron Customer Support Portal — support-only, not e-commerce.
2. Asteron Employee Workspace — role-based employee operations.

Customer Portal initial sections:
- Dashboard: support activity, open cases, pending refunds, tracking shortcuts.
- AI Support Chat: chat, history, citations, human escalation.
- My Orders: order details, shipments and tracking.
- My Support Cases: create, reply, messages and status.
- My Refunds: requests, status and decision details.
- My Account: profile, password and preferences.

Explicitly out of scope: storefront, product purchasing, cart, checkout,
purchase/payment functionality, order modification and cancellation.

Shared platform capabilities: AI/RAG/tool calling, human approval,
guardrails, security, evaluation and monitoring.

### Q2. Roles and permissions

Roles remain: customer, support_agent, support_lead, admin.

- Customer: own customer-level data only.
- Support Agent: assigned cases and unassigned queue; customer support;
  read-only support customer/order lookup; customer replies and internal
  notes. Cannot view other agents' assigned cases or reassign cases.
- Support Lead: team-wide cases, conversations and customer support
  context; assignment/reassignment; escalation; team analytics; higher
  refund approval limits.
- Admin: tenant-wide user/customer administration, document lifecycle,
  system configuration, analytics, monitoring and audit access.

Admin is explicitly NOT a refund approver. Do not collapse support_lead
into admin or grant lead all admin permissions.

### Q3. Customer onboarding and identity

- Invitation-only onboarding; public registration is disabled.
- Initially, only Admin can create customer invitations and customer
  login accounts.
- Invitations are delivered by email.
- Invitation tokens are cryptographically secure, single-use and stored
  hashed, never in plaintext.
- Invitation expiry: 48 hours.
- Resend generates a new token and invalidates the old token.
- Invitation states: pending, accepted, expired, revoked.
- Account states are separate: active and disabled.
- Invitations link to existing customer records; do not create duplicate
  customer identities.
- One customer record can have multiple independent login accounts,
  especially for wholesale customers.
- Linked customer accounts initially have identical customer-level
  permissions and share authorized customer-level orders, shipments
  and support history. Each login has independent credentials and
  account status. Users cannot manage another linked user's credentials.
- Email is unique within a tenant; the same email may exist in different
  tenants. Within one tenant, an email already linked to another
  customer record cannot be invited again.
- Disabling an account blocks new login and existing authenticated API
  access. Re-enabling requires fresh authentication.
- Password reset uses verified email and single-use, time-limited tokens.
- Preserve Argon2 hashing, login rate limiting and audit logging.
- Account creation, disablement, enablement and role management are
  Admin-only.

Schema proposal, subject to source inspection: nullable customer_id FK
on users (staff accounts null), plus a dedicated customer_invitations
table. Verify actual User/Customer models, uniqueness constraints,
existing customer records and tenant-scoped FK conventions before
designing migrations. Do not assume these fields or tables already exist.

Proposed invitation API contracts:
- POST /admin/customers/{customer_id}/invitations
- GET /admin/customer-invitations
- POST /admin/customer-invitations/{id}/resend
- POST /admin/customer-invitations/{id}/revoke
- PATCH /admin/customer-users/{user_id}/status
- POST /auth/activate-invitation

Existing login and /me contracts should be extended safely, not replaced
without need.

### Q4. Customer directory

- Admin: full customer directory and account administration.
- Support Agent and Support Lead: read-only customer search and support
  context.
- Customer profile modification: Admin only.
- Proposed staff APIs:
  GET /support/customers
  GET /support/customers/{customer_id}
  GET /support/customers/{customer_id}/orders
  GET /support/customers/{customer_id}/cases
- Search by name, email, customer number and customer type; paginate
  and enforce tenant scope.
- Never expose password hashes, invitation tokens or authentication data.

### Q5. Support cases and assignment

Visibility:
- Agent: assigned cases and unassigned queue; no other agents' assigned
  cases.
- Lead/Admin: team/tenant-wide visibility and assignment oversight.

Assignment:
- New cases enter unassigned queue.
- Manual assignment is the default.
- Only Lead/Admin can assign or reassign.
- Automatic workload-based assignment is a future configurable option,
  disabled initially.
- Record assignment history, actor, timestamp, previous assignee and
  reason.
- Agents can escalate cases to Support Lead.

Approved statuses:
open, in_progress, waiting_on_customer, waiting_on_internal, resolved,
closed.

Transitions:
- Customer reply may move an eligible case to in_progress.
- Resolved cases may reopen on customer reply.
- Closed cases require Lead/Admin authorization to reopen.
- Status changes are audited.
- Inspect existing DB constraints and existing case data before migration.

Messages:
- Customer-visible messages can be viewed/replied to by customer and
  authorized staff.
- Internal notes are staff-only.
- Customer API must not accept is_internal; backend forces customer
  messages to public.
- Internal notes must never appear in customer APIs, portal or
  customer-facing AI responses.
- Preserve sender identity, role and timestamp.

### Q6. Refunds

Preserve all existing business rules:
- 7-day refund window.
- Delivered order required.
- Duplicate pending/approved requests blocked.
- Agent approval limited by configured amount (currently $500 default).
- Lead may approve higher amounts.
- Self-review prohibited.
- Admin cannot approve refunds.

Customer can view own refund requests, status, amount, reason and
decision details. Internal reviewer notes are never customer-visible.
Staff refund queue is available to Agent and Lead.

### Q7. Knowledge Base and AI security

- Admin-only upload, metadata editing, visibility changes, archive,
  deletion and lifecycle management.
- Agent/Lead can search and read public and internal documents.
- Customer retrieval is public-only.
- Internal documents and internal notes must never leak to customer
  responses.
- Preserve existing RAG visibility filters, tenant isolation and cache
  security.

### Q8. Conversations and AI

- Preserve existing LangGraph architecture.
- AI conversations and support cases remain separate entities but can
  be linked.
- Customer starts AI chat; AI handles order, tracking, refund and support
  queries; complex issues create/escalate to a linked support case.
- Agent sees conversation context for assigned cases and can generate
  AI reply drafts, review them and then send customer-visible replies.
- Lead has team-wide conversation visibility; Admin tenant-wide
  visibility and optional reply capability.
- Customer sees own conversations only.
- Internal notes and internal knowledge never reach customer-facing AI.

### Q9. Orders and shipments

- Customer: own orders, shipments and tracking events.
- Agent/Lead/Admin: read-only, tenant-scoped support lookup.
- No order modification or cancellation in current scope.
- Preserve ownership checks, tenant filters, RLS and composite FKs.

### Q10. Analytics and monitoring

Analytics:
- Agent: personal workload and performance.
- Lead: team performance, cases, refunds and AI quality.
- Admin: tenant-wide analytics, usage, AI quality, health and audit.

KPIs include case volume/backlog, first response time, resolution time,
escalation rate, refund approval/rejection, AI resolution/escalation,
latency, token usage and agent workload/productivity. Include historical
reporting and date filters.

Monitoring has three separate layers:
1. Application health: API availability/latency, DB/Redis connectivity,
   errors and background task failures.
2. AI monitoring: Gemini latency/failures, token usage/cost, RAG quality,
   fallback usage and human escalation/refund approval events.
3. Security/audit: login events, user/role changes, document changes,
   refund decisions, case assignment/status changes and suspicious access.

Preserve Langfuse tracing. Business analytics, application health and
security audit are separate capabilities/APIs.
Agent has no system monitoring access; Lead has limited operational
monitoring; Admin has full tenant-level monitoring/audit access.

### Q11. Settings

- Admin: tenant-wide settings, assignment automation, refund limits,
  AI model/RAG configuration, rate limits and security settings.
- Lead: team operational settings only.
- Agent: personal preferences only.
- Secrets must never be exposed through APIs or UI.
- Validate configuration changes and audit them.

### Q12. Implementation guardrails

- These are approved product requirements, not proof that proposed
  endpoints, models or fields already exist.
- Inspect actual source, models, migrations, routes and tests before
  implementation.
- Preserve all existing uncommitted work.
- Preserve tenant isolation, RLS, ownership checks, refund rules and
  security controls.
- Do not duplicate existing functionality.
- Do not silently expand product scope or change approved permissions.
- Implement backend contracts before connecting frontend screens.
- Add regression tests for role permissions and tenant boundaries.
- No commit, push, reset, rebase, stash, reseed or destructive operation
  without explicit user approval.

### Q13. Approved implementation sequence

1. Record and reconcile approved architecture documentation.
2. Inspect existing models, routes, migrations and tests; map each
   approved requirement to existing implementation or a verified gap.
3. Backend foundation: customer identity, invitation lifecycle,
   authentication and account security.
4. Customer support APIs: customer directory, case messaging,
   refund history/status and support data access.
5. Employee operations: case assignment/escalation, conversations,
   knowledge management and admin access control.
6. Analytics, monitoring and system configuration.
7. Connect Customer Portal and Employee Workspace to verified APIs.
8. Run regression, security, tenant-isolation and frontend tests.
9. Update PROGRESS.md and PROJECT_HANDOVER.md after each milestone.

No source implementation is implied by this decision record.

---

## R. Customer Identity and Support Operations ? Initial Implementation Handover (2027-01-02)

### R1. Source changes

The approved Customer-vs-User identity refactor has been implemented
in source, but is not yet database- or integration-test-validated.

- Customer login Users link to a Customer business identity.
- Customer-owned Orders, SupportCases and Conversations use Customer
  identity rather than an individual login User.
- Conversations retain `created_by_user_id` for actor attribution.
- Shipment ownership continues through the owning Order.
- User IDs remain actor references for audit logs, refund reviewers
  and request/message authors.
- Case workspace and staff case messaging services are present.
- Support Leads have staff case read/workspace/message access.
- Case assignment validation remains restricted; Leads cannot assign
  a case to a customer login account.
- Small/large seed source has been updated for Customer ownership.

### R2. Migration status

- Database revision 0016 introduced Customer identity and linked
  existing customer Users.
- Migration 0017 source moves ownership to Customer identity and adds
  composite Case-to-Order ownership integrity.
- Both `copilot` and `copilot_fullscale` were previously verified at
  revision 0016.
- Migration 0017 is currently an un-applied source file.
- Do not run `alembic upgrade` without explicit database-specific
  approval.

### R3. Legacy data blocker

Preflight found five SupportCase/Order ownership mismatches in
`copilot`:

- CASE-1060 linked to AST-1001
- CASE-1061 linked to AST-1002
- CASE-1062 linked to AST-1003
- CASE-1063 linked to AST-1004
- CASE-1064 linked to AST-1026

The case Customer and linked Order Customer do not match. These are
legacy small-seed records. Their messages include customer and agent
actors. No automatic reassignment, order unlinking or deletion has
been performed.

`copilot_fullscale` has zero mismatches in this preflight.

Resolve the legacy data policy with the user before applying 0017 to
`copilot`. Do not reset or reseed either database.

### R4. Validation status

Verified:
- Python compileall passed.
- Ruff passed across app, tests and migrations.
- git diff --check found no whitespace errors.
- `python -m pytest --collect-only -q` collected 256 tests.
- Affected inspected files were checked for UTF-8 BOM; the remaining
  BOM in `app/services/case_workspace.py` was removed.

Not yet verified:
- Integration tests against migration 0017.
- Full regression suite after the ownership refactor.
- Migration upgrade/downgrade behavior on an approved test database.
- Runtime behavior of all changed API and service paths.

The `pytest` executable initially reported `ModuleNotFoundError: app`;
`python -m pytest` collected successfully from the repository root.

### R5. Safe continuation sequence

1. Preserve the current uncommitted working tree.
2. Decide how to handle the five legacy mismatches without losing
   case history or changing actor attribution.
3. Obtain explicit approval for an isolated test database and its
   migration.
4. Validate 0017 against the approved database.
5. Run targeted Customer ownership, Lead permissions, case messaging,
   conversation and order/shipment tests.
6. Run the full regression suite.
7. Review all diffs and update progress/handover with actual results.

No database migration, reset, reseed, commit or push is authorized by
this handover entry.
### R6. Validation update (2027-01-02)

This section supersedes the earlier R1-R5 statements that described
migration 0017 and integration tests as pending. Those statements were
accurate at the time of the initial handover but are no longer current.

**Database state**
- `copilot_migration_test`: migration 0017 successfully applied.
- `copilot_test_suite`: restored from the validated 0017 snapshot;
  migration revision 0017 and all 28 table row counts match the source.
- `copilot` and `copilot_fullscale`: remain at revision 0016.
- The original databases were not reset, reseeded or migrated.
- `copilot` still has five legacy SupportCase/Order ownership
  mismatches. Do not apply 0017 to it until the user approves a
  resolution policy.
- `copilot_test_suite` is the approved isolated regression-test DB.
  Redis DB 15 was used for test isolation.

**Test evidence**
- Focused regression tests: 112 passed in 269.23s.
- Full regression suite: 256 passed in 427.77s.
- Python compileall passed.
- Ruff passed for app, tests and migrations.
- `git diff --check` passed; LF/CRLF conversion warnings only.
- CI and frontend build/type checks have not yet been verified.

**Validated implementation details**
- Chat API passes authenticated `customer_id` into graph state.
- LangGraph tool execution reconstructs the user context with both
  login User ID and Customer ID.
- Refund-limit test fixtures now use separate Customer and User
  identities, preserving User IDs for actor attribution.
- Staff and unknown-role test doubles represent unlinked accounts
  with `customer_id=None`.
- Customer deduplication test creates and removes its linked Customer
  record.

**Continuation rules**
1. Preserve the current uncommitted working tree.
2. Do not modify original databases without explicit approval.
3. Resolve the five `copilot` legacy mismatches without silently
   transferring case ownership or exposing message history.
4. Continue the cumulative P1/P2/P3 audit against actual routes,
   services, models, migrations and tests. Distinguish implemented
   service logic from complete, verified product workflows.
5. Verify frontend contracts, role-specific navigation, authentication
   and API integration before considering the frontend complete.
6. Run frontend checks and CI before claiming those checks passed.
7. Update this handover and PROGRESS.md after each verified milestone.

No commit or push has been performed. All current source and frontend
changes remain uncommitted.


### R7. Case Assignment Authorization Update (2027-01-02)

**Permission contract verified**
- Support Agents may update case status and priority.
- Only Support Leads and Admins may change case assignment.
- Agent assignment and unassignment requests return HTTP 403.
- Lead assignment and unassignment requests succeed.
- Invalid customer assignee returns HTTP 400.
- API translates the service-level `CasePermissionError` into HTTP 403.
- Explicit null assignment is treated as an assignment change; omitted assignment is not.

**Regression evidence**
- Focused case service/API tests: 6 passed in 23.84s.
- Full suite: 256 passed in 416.11s using `copilot_test_suite` and Redis DB 15.
- Compileall and Ruff passed.
- `git diff --check` passed; only LF/CRLF conversion warnings appeared.

This is the latest case-assignment validation result and supersedes the earlier full-suite timing in R6. Original databases remain unchanged. No migration, commit or push was performed.

### R8. Customer Case Messaging (2027-01-02)

**API contract**
- Customer GET and POST `/cases/{case_id}/messages` implemented.
- Reads return public messages only.
- POST accepts body only; extra fields are forbidden.
- Sender identity comes from the authenticated account.
- Tenant, case ownership and linked Customer identity are validated.
- Customer replies are stored with `sender_role="customer"` and `is_internal=false`.
- Same-Customer linked accounts share conversations.
- Other Customers receive 404.
- Staff messaging and internal notes remain unchanged.
- No migration was needed.

**Validation**
- Focused API test: 1 passed in 9.73s.
- Focused case tests: 6 passed in 24.18s.
- Full suite: 256 passed in 394.09s.
- Compileall and Ruff passed.
- Tests used `copilot_test_suite` and Redis DB 15.

Original databases remain unchanged. No migration, commit or push was performed.

### R9. Backend Progress and CI Update (2027-01-02)

**Verified backend state**
- Customer case messaging endpoints are implemented:
  - `GET /cases/{case_id}/messages`
  - `POST /cases/{case_id}/messages`
- Customer access is tenant- and Customer-scoped.
- Customer reads expose public messages only.
- Customer POST payloads reject extra fields; sender identity and role come from authentication.
- Linked accounts of the same Customer can access the shared case conversation; other Customers receive 404.
- Staff messaging and internal notes remain supported.
- Case assignment changes are restricted to Support Leads and Admins. Support Agents may update status and priority but cannot assign or unassign cases.
- No migration was required for these case workflow changes.

**Latest validation evidence**
- Full regression suite: 256 passed in 394.09s.
- Focused customer messaging API test: 1 passed.
- Focused case service/API tests: 6 passed.
- Ruff and Python compileall passed.
- Regression tests used `copilot_test_suite` and Redis DB 15.
- Original `copilot` and `copilot_fullscale` databases remain protected and unchanged.

**CI configuration**
- Workflow: `.github/workflows/ci.yml`.
- Triggers: all branch pushes and pull requests targeting `main`.
- Runner: Ubuntu, Python 3.13, 45-minute job timeout.
- Services: PostgreSQL 17 with pgvector and Redis 8.
- Steps: dependency installation, Ruff, pip-audit, Alembic upgrade, small seed, full pytest suite and Docker image build.
- CI workflow changes are included in local commit `2702ec1`.
- GitHub Actions runs on earlier remote commits, including `e244596`, succeeded.
- The latest local commit has not been pushed. GitHub Actions has therefore not yet verified commit `2702ec1`.

**Git and PR state**
- Working branch: `wip/large-seed`.
- Local HEAD: `2702ec1`.
- Remote branch head: `e244596`.
- PR #4 is open and unmerged.
- Local branch is one commit ahead of the remote branch.
- Do not push without explicit user approval.

**Protected database state and outstanding issue**
- `copilot_migration_test` and `copilot_test_suite` were validated at migration 0017.
- Original `copilot` and `copilot_fullscale` remain at migration 0016.
- Five legacy SupportCase/Order Customer ownership mismatches remain in `copilot`.
- Do not migrate, reset, reseed or otherwise modify original databases without explicit approval.
- Continue to preserve the cumulative backend audit findings and update this handover after verified backend milestones.

This R9 entry supersedes older continuation notes that described the current CI workflow as unverified/unconfigured or the latest backend changes as uncommitted. Historical entries are retained for traceability.
