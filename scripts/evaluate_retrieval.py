import json
from pathlib import Path

from sqlalchemy import select

from app.db.models import Tenant
from app.db.session import SessionLocal
from app.rag.retrieval import search

DATASET = json.loads((Path(__file__).parent.parent / "eval" / "dataset.json").read_text(encoding="utf-8"))
CASES = DATASET["rag_cases"]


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
    success = case["expected_source"] in titles

    passed += int(success)

    print(f"\n[{case['id']}] Company: {case['company']}")
    print(f"Question: {case['question']}")
    print(f"Expected: {case['expected_source']}")
    print(f"Retrieved: {titles}")
    print(f"Result: {'PASS' if success else 'FAIL'}")

print(f"\nRetrieval Recall@5: {passed}/{len(CASES)} = {passed / len(CASES):.2%}")

if passed != len(CASES):
    raise SystemExit(1)
