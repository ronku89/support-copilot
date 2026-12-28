from sqlalchemy import select

from app.db.models import Tenant
from app.db.session import SessionLocal
from app.rag.retrieval import search


CASES = [
    {
        "company": "acme",
        "question": "How many days after delivery can customers request a refund?",
        "expected": "acme_refund_policy.md",
    },
    {
        "company": "acme",
        "question": "Are opened software products refundable?",
        "expected": "acme_refund_policy.md",
    },
    {
        "company": "acme",
        "question": "How are refunds paid and how long does processing take?",
        "expected": "acme_refund_policy.md",
    },
    {
        "company": "globex",
        "question": "How many days after delivery can customers request a refund?",
        "expected": "globex_refund_policy.md",
    },
    {
        "company": "globex",
        "question": "Is a receipt required for a refund?",
        "expected": "globex_refund_policy.md",
    },
    {
        "company": "globex",
        "question": "Are refunds paid as store credit?",
        "expected": "globex_refund_policy.md",
    },
]


with SessionLocal() as session:
    tenants = {
        tenant.slug: tenant.id
        for tenant in session.scalars(select(Tenant)).all()
    }

if not all(case["company"] in tenants for case in CASES):
    raise SystemExit("Required tenants missing. Check database seed.")

passed = 0

for case in CASES:
    results = search(
        tenants[case["company"]],
        case["question"],
        limit=5,
    )

    titles = [item["title"] for item in results]
    success = case["expected"] in titles

    passed += int(success)

    print(f"\nCompany: {case['company']}")
    print(f"Question: {case['question']}")
    print(f"Expected: {case['expected']}")
    print(f"Retrieved: {titles}")
    print(f"Result: {'PASS' if success else 'FAIL'}")

print(f"\nRetrieval Recall@5: {passed}/{len(CASES)} = {passed / len(CASES):.2%}")

if passed != len(CASES):
    raise SystemExit(1)
