# AI Support Copilot — Project Handover

Complete A–Z handover so a new AI assistant can continue this project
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
- support_agent -> approve/reject refunds, view/update cases in own tenant.
- admin         -> tenant-wide access, document ingestion, case management.

Seed data models a traditional US retailer/wholesaler ("Asteron") with
orders, items, shipments, tracking events and refund windows so business
rules are concrete and testable.

Out of scope: no frontend, no real payments, no live carrier integrations,
no cloud deployment yet.
