# AI Support Copilot — Product Gap Analysis

## Purpose

This document compares the Product Roadmap with the currently inspected
application structure. It is an implementation assessment, not a claim
that every capability has passed end-to-end verification.

## 1. Existing API Surface

Registered routers:
- Authentication
- Chat and AI support
- Document upload
- Refund operations
- Health and readiness

Inspected endpoints:
- POST /auth/login
- GET /me
- POST /ask
- POST /chat
- POST document upload
- GET /health
- GET /ready
- GET refunds
- POST refund decision

Exact mounted URLs must be verified against router prefixes.

## 2. Existing AI Agent Tools

- lookup_order
- create_refund_request

The refund tool creates a request; it does not execute a payment.

Shipment lookup, return operations and support case operations have not
been identified in the inspected agent tool inventory.

## 3. Existing Database Entities

- Tenant
- User
- Order
- OrderItem
- Shipment
- ShipmentItem
- ShipmentEvent
- Document
- Chunk
- Conversation
- Message
- RefundRequest
- AuditLog

Base and TenantRow are foundational SQLAlchemy classes, not business
entities.

The newly added order and shipment models require migration and database
verification before they can be treated as deployed schema.

## 4. Capability Assessment

| Capability | Initial status | Evidence / gap |
|---|---|---|
| Authentication | Implemented | Login and current-user APIs |
| Tenant isolation | Implemented | Existing tenant-aware architecture |
| Policy RAG | Implemented | Retrieval, answer generation and citations |
| Customer AI chat | Implemented | Conversation history, ownership checks and follow-up question rewriting; automated tests passed |
| Order lookup | Implemented | Existing agent tool |
| Refund request | Implemented | Existing agent tool |
| Human refund approval | Implemented | Decision workflow and checkpoint |
| Refund processing lifecycle | Missing | Separate processing lifecycle not implemented |
| Shipment tracking | Partial | Models added; migration, APIs and agent tool pending |
| Return management | Missing | Dedicated return workflow not identified |
| Support case management | Missing | Case entities and APIs not identified |
| Agent operations | Missing | Assignment and case-management APIs not identified |
| Tenant administration | Partial | Admin role exists; management APIs not identified |
| Document administration | Partial | Upload exists; broader lifecycle requires review |
| AI quality and observability | Partial | Tools and scripts exist; current evaluation results need verification |
| Deployment and demo | Pending verification | Fresh setup and reproducible demo required |

## 5. Important Implementation Gaps

### A. Conversation continuity
Application-level conversation continuity is implemented and tested.

- Conversation history is loaded from PostgreSQL messages.
- The latest 10 previous messages are included as AI context.
- Follow-up questions are rewritten before intent classification.
- New conversations remain isolated.
- Each chat request uses a unique LangGraph checkpoint thread.
- Conversation IDs and checkpoint thread IDs remain separate.
- Conversation ownership and tenant isolation are enforced.

This design does not depend on reusing LangGraph checkpoint threads.

### B. Shipment support
Shipment-related models exist in the working tree. Before implementing
shipment APIs, verify migrations, constraints, seed data and tests.

### C. Returns and refunds
Return requests and refund requests are separate business concepts.
Refund approval and refund processing must also remain separate stages.

### D. Human support operations
A complete support case lifecycle is required:
creation, priority, assignment, agent review, escalation and resolution.

### E. Administration
Tenant admins need authorized operations for users, roles, policy
documents and tenant-level configuration.

## 6. Recommended Implementation Order

1. Validate the core customer chat experience with broader integration
   and evaluation tests.
2. Complete order and shipment support end to end.
3. Complete return and refund lifecycle.
4. Build support case management.
5. Build support agent operations.
6. Build tenant administration.
7. Run security, reliability and AI quality evaluations.
8. Complete deployment and reproducible portfolio demonstration.

## 7. Assessment Rules

- A model alone does not mean a feature is implemented.
- An API alone does not mean a business workflow is complete.
- A successful unit test alone does not prove an end-to-end workflow.
- Database changes require reviewed migrations.
- Completion requires implementation, tests, security verification and
  a reproducible demonstration.

## 8. Next Milestone

Complete and verify Order and Shipment Support, including database
migrations, tenant-aware constraints, shipment lookup APIs, authorized
agent tools, realistic seed data and automated tests.
