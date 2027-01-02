---
visibility: internal
---
# Asteron Cross-Tenant SOP

## Purpose
Ensure tenant data is never mixed or leaked across tenants.

## Scope
Covers all queries, documents, cases, and cache entries.

## Steps
1. Always filter by tenant_id in queries.
2. Never copy data from another tenant into a case or document.
3. If a customer references another tenant's order, do not look it up.
4. Report any suspected cross-tenant access to a support lead immediately.

## Exceptions
- No exceptions. Tenant isolation is mandatory.

## Escalation
Escalate suspected cross-tenant access to the admin team.

## References
See the RLS documentation and the Tenant Isolation tests.
