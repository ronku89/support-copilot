# Requirements

## Problem
Companies get repeated support questions. One system serves many companies,
and each company sees only its own data.

## Users
- customer: asks questions, checks own orders, requests refunds
- support_agent: approves or rejects refunds of own company
- admin: uploads policy documents of own company

## Must do
1. Answer from policy documents with citations; say "I don't know" if not found
2. Return order status from the database
3. Refund only after human approval
4. Login, tenant isolation, rate limiting, caching
5. Block prompt injection, mask PII
6. Evals, tracing, cost and latency tracking

## Quality targets (initial, verify with evals)
- No cross-tenant data leak: 0 allowed
- No refund without approval: 0 allowed
- Typical answer under 8 seconds

## Out of scope
Frontend UI, real payments, voice, multiple languages
