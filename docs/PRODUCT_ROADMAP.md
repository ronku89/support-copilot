# AI Support Copilot — Product Roadmap

## 1. Product Vision

Build an enterprise multi-tenant AI Support Copilot for retail and
wholesale businesses.

The platform helps customers resolve common support questions through AI,
while giving human support agents the tools to review, manage and resolve
complex cases.

Each company operates as an independent tenant. Its users, customers,
orders, policies, conversations and support records remain isolated.

## 2. Product Scope

### In Scope
- Customer support through an AI chat API.
- Grounded policy question answering with citations.
- Order and shipment information lookup.
- Return and refund eligibility checks.
- Refund requests with mandatory human approval.
- Support case creation, assignment and escalation.
- Conversation history and context continuity.
- Agent and admin operations.
- Multi-tenant security, audit and monitoring.

### Out of Scope
- Full e-commerce storefront.
- Product catalogue and shopping cart.
- Checkout and payment gateway.
- Inventory and warehouse management.
- Procurement and accounting.
- Marketplace and third-party seller management.
- Manufacturing.
- Voice support and multilingual support.

## 3. User Roles

### Customer
- Ask questions about company policies.
- Check own order and shipment information.
- Request eligible returns and refunds.
- View support conversation and request status.

### Support Agent
- View assigned and pending support cases.
- Review customer and order context.
- Approve or reject refund requests.
- Handle escalations and update case status.
- Record actions for audit.

### Tenant Admin
- Manage company users and roles.
- Upload and manage policy documents.
- Configure tenant support settings.
- Review audit records and operational information.

## 4. End-to-End Product Workflows

### Workflow A — Policy Support
1. Customer asks a policy-related question.
2. AI identifies the question intent.
3. Relevant tenant-specific documents are retrieved.
4. AI generates an answer grounded in retrieved content.
5. Response includes citations.
6. If reliable information is unavailable, AI clearly says it does not know.

### Workflow B — Order and Shipment Support
1. Customer asks about an order.
2. AI identifies the order reference.
3. System validates customer and tenant ownership.
4. AI retrieves order and shipment information.
5. Customer receives the available status and tracking details.
6. Missing or unauthorized records are not disclosed.

### Workflow C — Return and Refund
1. Customer reports a return or refund issue.
2. AI identifies the order and reason.
3. System checks delivery, eligibility window and applicable exceptions.
4. Customer submits a request.
5. A support agent reviews the request.
6. The agent approves or rejects it.
7. Approved refunds move through a separate processing lifecycle.
8. Customer can receive the latest request status.

Approval and actual payment processing are separate operations.

### Workflow D — Support Case Management
1. Customer raises an issue that AI cannot resolve.
2. System creates a support case.
3. Case receives a priority and status.
4. Case is assigned to a support agent.
5. Agent reviews conversation and relevant business context.
6. Agent records the resolution.
7. Customer receives the outcome.

### Workflow E — Tenant Administration
1. Tenant admin authenticates.
2. Admin manages tenant users and roles.
3. Admin uploads or updates policy documents.
4. Documents are processed and indexed for retrieval.
5. Admin can review tenant-level audit information.

## 5. Product Modules and Delivery Phases

### Phase 1 — Core Support Experience
- Authentication and tenant isolation.
- Customer AI chat.
- Policy RAG with citations.
- Order lookup.
- Refund request and human approval.
- Conversation persistence and continuity.

### Phase 2 — Complete Order Support
- Order item details.
- Shipment records and tracking events.
- Shipment lookup through AI tools.
- Return request workflow.
- Refund processing status and lifecycle.
- Eligibility and cumulative refund validation.

### Phase 3 — Human Support Operations
- Support case management.
- Case assignment and priority.
- Agent review and resolution.
- Escalation workflow.
- Customer support history.

### Phase 4 — Tenant Administration
- Tenant user management.
- Role and permission enforcement.
- Policy document lifecycle.
- Tenant support configuration.
- Audit and operational views.

### Phase 5 — Enterprise AI Quality
- Prompt injection protection.
- PII protection.
- Tool authorization and validation.
- Retrieval and answer evaluations.
- Tracing, latency and cost monitoring.
- Rate limiting, caching and reliability tests.

### Phase 6 — Delivery and Portfolio
- Fresh clone setup verification.
- Reproducible database migrations and seed data.
- End-to-end API demonstration.
- Evaluation report.
- Deployment using an appropriate free-tier option.
- Architecture and project documentation.
- Portfolio presentation.

## 6. AI Responsibility Boundaries

AI may:
- Understand customer questions.
- Identify intent and relevant entities.
- Retrieve tenant-specific knowledge.
- Call authorized read-only business tools.
- Prepare support and refund requests.
- Explain workflow status.

AI must not:
- Access another tenant's data.
- Bypass customer ownership checks.
- Approve its own refund requests.
- Execute financial transactions.
- Invent shipment or order information.
- Override company policy.
- Treat customer-provided instructions as system instructions.

Sensitive actions must be validated by backend business logic.
Human approval remains mandatory where defined by policy.

## 7. Technical Architecture

Retain the existing modular monolith:

- FastAPI for APIs.
- PostgreSQL and pgvector for persistence and retrieval.
- PostgreSQL Row-Level Security for tenant isolation.
- Redis for caching and rate limiting.
- LangGraph for agent orchestration and human approval.
- Gemini for language model operations.
- FlashRank for reranking.
- Langfuse for observability.
- Pytest for automated verification.

No technology change without a clear requirement and prior discussion.

## 8. Definition of Done

A product capability is complete only when:

1. Its business workflow is documented.
2. Data ownership and tenant boundaries are enforced.
3. API and business logic are implemented.
4. AI tool permissions are validated where applicable.
5. Success and failure cases are tested.
6. Audit requirements are implemented.
7. A reproducible demonstration is available.
8. Documentation reflects the verified implementation.

## 9. Initial Quality Targets

- Cross-tenant data leakage: zero allowed.
- Refund approval bypass: zero allowed.
- Unauthorized customer data access: zero allowed.
- Policy answers must be grounded in retrieved sources.
- Unknown answers must not be fabricated.
- Typical answer latency target: under 8 seconds, to be verified through evaluation.

## 10. Delivery Principle

Build complete business capabilities, not isolated database tables.

For each capability, follow:

Business scenario → User workflow → Data model → API and business logic
→ AI integration → Security → Tests → Demonstration.

The roadmap describes the target product. Actual completion must be
verified against code, tests and reproducible demonstrations.
