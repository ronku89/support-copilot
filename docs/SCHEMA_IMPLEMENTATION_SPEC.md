# Support Copilot — Schema Implementation Specification

## 1. Product Scope

Enterprise Multi-Tenant AI Support Copilot for Retail & Wholesale Businesses.

Asteron is the initial fictional US-based retailer and wholesaler tenant.
It purchases branded products from suppliers, owns its inventory, and sells
to individual and business customers through online and physical channels.

This project is a customer support platform, NOT a retail ERP or e-commerce platform.

Out of scope:
- Product catalogue management
- Shopping cart and checkout
- Procurement and supplier management
- Warehouse and inventory management
- Payment gateway processing
- Accounting and manufacturing
- Marketplace and seller portals

## 2. User Roles

Initial roles:
- customer: access own orders, conversations, cases and requests
- support_agent: handle authorized customer support cases and decisions
- admin: tenant administration and policy/document management

Future role extensions require explicit authorization rules.

Never trust role, tenant ID or permissions supplied by the LLM or user text.

## 3. Existing Tables

Retain and extend only where required:
- tenants
- users
- orders
- documents
- chunks
- conversations
- messages
- refund_requests
- audit_logs

Existing refund_requests.status remains the approval decision status:
- pending
- approved
- rejected

Existing migrations 0001-0009 are immutable.
All schema changes must use new Alembic migrations.

## 4. Support Case Management

New entities:

### support_cases
- tenant_id
- case_number
- customer_id
- optional order_id
- subject
- description
- category
- priority
- status
- optional assigned_to
- created_at
- updated_at
- resolved_at
- closed_at

### case_messages
- case_id
- sender_id
- message content
- message type
- created_at

### case_assignments
- case_id
- assigned_to
- assigned_by
- assignment timestamp
- optional assignment reason

### case_status_history
- case_id
- previous status
- new status
- changed_by
- reason
- changed_at

Assignment and status history are append-only business records.

Current assignee and current status remain available on support_cases.

A case can contain multiple complaints and multiple conversations.
Customer and employee access must be enforced server-side.

## 5. Order and Delivery Support

Existing orders table remains the authoritative order record.

### order_items
Stores purchased product snapshots:
- order_id
- product name snapshot
- SKU snapshot
- quantity
- unit price
- line total
- currency

No product catalogue is introduced.

### shipments
Stores support-facing shipment information:
- order_id
- shipment reference
- carrier
- tracking reference
- status
- shipped_at
- delivered_at

### shipment_items
Connects shipments to order_items:
- shipment_id
- order_item_id
- shipped quantity
- delivered quantity

### shipment_events
Append-only tracking history:
- shipment_id
- event type
- event description
- event timestamp
- optional location or carrier metadata

One order may have multiple shipments.
One shipment may contain multiple order items.
One order item may be delivered across multiple shipments.

Shipment status must not be inferred only from order status.

No inventory or warehouse management functionality.

## 6. Returns

### return_requests
- order_id
- requested_by
- reason
- requested resolution
- eligibility result
- eligibility reason
- status
- reviewed_by
- reviewed_at
- created_at

### return_items
- return_request_id
- order_item_id
- requested quantity
- approved quantity
- received quantity, where applicable

Return status and eligibility must be validated by backend services.

Possible requested resolutions:
- refund
- replacement

A return request does not automatically authorize a refund.

## 7. Refunds

Extend existing refund_requests. Do not create a duplicate refunds table.

Preserve existing fields and semantics:
- order_id
- requested_by
- amount
- reason
- status
- reviewed_by
- reviewed_at
- thread_id

Add processing lifecycle fields:
- processing_status
- processed_at
- failure_reason

Approval status:
- pending
- approved
- rejected

Processing status:
- not_started
- processing
- processed
- failed

Approval does not mean money has been transferred.

### refund_request_items

Each refund request can contain multiple item lines:
- refund_request_id
- order_item_id
- optional return_item_id
- quantity
- requested amount
- approved amount

A refund may be associated with a return item, but policy-defined exceptions
may permit a refund without a physical return.

### Refund validation rules

- Refund amount cannot exceed the eligible amount.
- Refunded quantities cannot exceed purchased quantities.
- Previously refunded quantities and amounts must be considered.
- Concurrent requests must be protected by database transactions and locking.
- Money must use NUMERIC, never floating point.
- Refund approval requires authorized human review.
- Actual payment processing remains outside project scope.

Initially, allow only one active refund request per order.
An active request includes pending, approved but unprocessed, processing,
or failed requests awaiting resolution/retry.

Processed and rejected requests are no longer active.
The active-refund unique index must be redesigned to reflect this lifecycle.
Use tenant_id together with order_id in the new index.

## 8. Return and Refund Eligibility

Asteron standard policy:
- Normal return and refund requests are eligible within 7 calendar days
  from the delivery date.
- Damaged, defective and wrong-item cases may qualify for policy-defined
  exceptions.
- Eligibility must use authoritative order and delivery records.
- Exception handling must be explicitly authorized and auditable.

The AI must never independently override eligibility or approve an exception.

## 9. Conversations and AI

Existing conversations and messages remain separate from support cases.

Conversation relationships:
- conversation belongs to one user
- conversation may be linked to one support case
- messages belong to a conversation
- a support case may have multiple conversations
- a conversation may exist without a support case

Conversation continuity:
- PostgreSQL messages are the source of conversation history.
- Each chat request loads the previous messages from the same
  tenant-owned conversation.
- Only the most recent 10 previous messages are included as AI context.
- A new conversation must never receive history from another conversation.
- Conversation ownership must be checked server-side.

LangGraph checkpoint isolation:
- Every chat request receives a unique checkpoint thread ID.
- The checkpoint thread ID is separate from the conversation ID.
- Refund approval and resume operations use the checkpoint thread
  associated with that specific request.
- Checkpoint thread ownership must be registered and tenant-validated.
- Conversation history must not depend on LangGraph checkpoint persistence.

## 10. Policy and RAG

Retain documents and chunks.

Plan for:
- policy versions
- effective dates
- expiry dates
- approval and publication lifecycle
- superseded policy handling
- source citations

The AI must not present expired or superseded policy content as current.
If reliable policy evidence is unavailable, it must say so.

## 11. Tenant Isolation and Security

Every tenant-owned business table must have tenant_id.

Use:
- PostgreSQL Row Level Security
- explicit USING and WITH CHECK policies
- composite tenant-aware foreign keys
- tenant-aware unique constraints and indexes
- authenticated server-side tenant context
- backend authorization for every sensitive operation

Every referenced parent table must have the required
UNIQUE (tenant_id, id) constraint.

Customers access only their own records.
Employees access only records permitted by their role and assignment.

Sensitive actions require authorization, approval where applicable,
and audit logging.

AI-generated instructions never authorize business actions.

Audit, assignment, shipment and status histories should be append-only.

## 12. Data Standards

- UUID primary keys
- UTC timezone-aware timestamps
- NUMERIC for money
- Explicit currency code; Asteron uses USD
- Controlled status values and database constraints
- JSONB only for genuinely flexible metadata
- Same-tenant composite foreign keys
- Idempotency and concurrency protection for sensitive operations

## 13. AI Agent Capabilities

The LangGraph agent may:
- classify support intent
- answer policy questions using RAG
- retrieve authorized order and shipment information
- create support cases
- retrieve case status and history
- initiate eligible return and refund requests

The agent must not:
- bypass tenant or customer ownership checks
- independently approve refunds
- claim a refund has been processed without confirmation
- invent shipment or payment status

## 14. Quality and Acceptance Targets

- Zero cross-tenant data leaks
- Zero unauthorized customer or employee access
- Zero refund execution without required approval
- No unsupported policy claims
- Correct handling of partial shipments
- Correct handling of partial returns and refunds
- Safe retries and concurrent approval handling
- Auditable case, return and refund transitions
- Graceful handling of database, Redis and LLM outages

## 15. Implementation Order

1. Finalize entity relationships and constraints.
2. Implement order items and shipment schema.
3. Implement support case schema.
4. Implement return and refund schema.
5. Implement conversation and policy improvements.
6. Add RLS policies and database privileges for all new tables.
7. Update SQLAlchemy models.
8. Create and review Alembic migrations.
9. Add realistic Asteron sample data.
10. Implement backend services and APIs.
11. Integrate authorized tools with LangGraph.
12. Add security, concurrency, failure and evaluation tests.

## 16. Implementation Rules

- Never edit an already-applied migration.
- Inspect existing constraints before changing business semantics.
- Preserve the existing database backup.
- Do not delete existing test fixtures without review.
- Keep the modular monolith architecture.
- Do not expand the project into a full retail ERP.
- Update documentation and tests alongside schema changes.
