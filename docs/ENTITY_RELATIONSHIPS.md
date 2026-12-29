# Entity Relationships — Support Copilot

## 1. Tenant and Identity

tenants
  ├── users
  ├── orders
  ├── conversations
  ├── support_cases
  ├── documents
  ├── refund_requests
  └── audit_logs

Every tenant-owned record belongs to exactly one tenant.
All tenant-owned relationships must enforce same-tenant ownership.

## 2. Customers and Orders

users
  └── orders
        └── order_items

- One customer can have multiple orders.
- Each order contains purchased item snapshots.
- order_items stores product name, SKU, quantity, unit price,
  line total and currency.
- No product catalogue is introduced.

## 3. Orders and Shipments

orders
  ├── order_items
  └── shipments
        ├── shipment_items
        └── shipment_events

- One order may have multiple shipments.
- One shipment may contain multiple order items.
- One order item may be fulfilled through multiple shipments.
- shipment_items tracks shipped and delivered quantities.
- Shipment events preserve tracking history.
- Shipment status is independent of order status.

## 4. Support Cases

support_cases
  ├── case_messages
  ├── case_assignments
  └── case_status_history

support_cases:
- customer_id -> users.id
- order_id -> orders.id (nullable)
- assigned_to -> users.id (nullable)
- unique (tenant_id, case_number)

case_messages:
- case_id -> support_cases.id
- sender_id -> users.id

case_assignments:
- case_id -> support_cases.id
- assigned_to -> users.id
- assigned_by -> users.id

case_status_history:
- case_id -> support_cases.id
- changed_by -> users.id

A case may have multiple messages and assignment/status history.
Assignment and status history are append-only.

## 5. Conversations

conversations:
- user_id -> users.id
- support_case_id -> support_cases.id (nullable)
- stable LangGraph thread identifier

messages:
- conversation_id -> conversations.id

One support case may have multiple conversations.
A conversation may exist without a support case.
AI conversations and business cases remain separate.

## 6. Returns

orders
  └── return_requests
        └── return_items

return_items:
- return_request_id -> return_requests.id
- order_item_id -> order_items.id
- requested_quantity
- approved_quantity
- received_quantity

A return request does not automatically approve a refund.

## 7. Refunds

orders
  └── refund_requests (existing)
        └── refund_request_items

refund_request_items:
- refund_request_id -> refund_requests.id
- order_item_id -> order_items.id
- return_item_id -> return_items.id (nullable)
- quantity
- requested_amount
- approved_amount

Preserve existing refund_requests and extend it.

Approval status:
- pending
- approved
- rejected

Processing status:
- not_started
- processing
- processed
- failed

Approval and actual processing are separate stages.
Initially, one active refund request is allowed per order.
Active-refund uniqueness must cover all active processing states.
Processed and rejected requests are no longer active.
Actual payment gateway integration is out of scope.

## 8. Knowledge Base

documents
  └── chunks

Future extensions:
- Policy versions
- Effective and expiry dates
- Approval and publication lifecycle
- Superseded policy handling

## 9. Audit Logs

users
  └── audit_logs

Audit logs record sensitive operations, including refund decisions,
case assignments, status changes and administrative actions.
Runtime users should not casually edit or delete audit records.

## 10. Tenant-Aware Foreign Keys

Every referenced tenant-owned parent must expose UNIQUE (tenant_id, id).

Use composite foreign keys:
- (tenant_id, customer_id) -> users(tenant_id, id)
- (tenant_id, order_id) -> orders(tenant_id, id)
- (tenant_id, case_id) -> support_cases(tenant_id, id)
- (tenant_id, conversation_id) -> conversations(tenant_id, id)
- (tenant_id, document_id) -> documents(tenant_id, id)
- (tenant_id, shipment_id) -> shipments(tenant_id, id)
- (tenant_id, order_item_id) -> order_items(tenant_id, id)
- (tenant_id, refund_request_id) -> refund_requests(tenant_id, id)

Existing refund_requests needs UNIQUE (tenant_id, id)
before refund item relationships are introduced.

## 11. Security

Every new tenant-owned table requires:
- tenant_id
- Row Level Security
- explicit USING and WITH CHECK policies
- appropriate application-role privileges
- tenant-aware foreign keys and indexes

Customer ownership and employee authorization must be checked
in backend services. Sensitive transitions must be transactional.

## 12. Implementation Boundary

This is a customer support platform, not a retail ERP.

Do not introduce product catalogue, inventory, warehouse,
procurement, shopping cart, marketplace, payment gateway
execution, accounting or manufacturing modules.

