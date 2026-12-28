import asyncio

import instructor
from google import genai
from ragas.embeddings import GoogleEmbeddings
from ragas.llms import InstructorLLM
from ragas.metrics.collections import (
    Faithfulness,
    AnswerRelevancy,
    ContextPrecision,
    ContextRecall,
)
from sqlalchemy import select

from app.core.config import settings
from app.db.models import Tenant
from app.db.session import SessionLocal
from app.rag.answer import answer_question
from app.rag.retrieval import search


CASES = [
    {
        "company": "acme",
        "question": "How many days after delivery can customers request a refund?",
        "reference": "Customers can request a refund within 7 days of delivery.",
    },
    {
        "company": "acme",
        "question": "Are opened software products refundable?",
        "reference": "Opened software products are not refundable.",
    },
    {
        "company": "acme",
        "question": "How are refunds paid and how long does processing take?",
        "reference": "Refunds are paid to the original payment method within 5 business days.",
    },
    {
        "company": "globex",
        "question": "How many days after delivery can customers request a refund?",
        "reference": "Customers can request a refund within 30 days of delivery.",
    },
    {
        "company": "globex",
        "question": "Is a receipt required for a refund?",
        "reference": "A receipt is required for a refund.",
    },
    {
        "company": "globex",
        "question": "Are refunds paid as store credit?",
        "reference": "Refunds are given as store credit.",
    },
]


async def score_with_retry(metric, metric_inputs, metric_name):
    for attempt in range(3):
        try:
            return await metric.ascore(**metric_inputs)
        except Exception as exc:
            error = str(exc)

            if "429" in error:
                delay = 60
            elif "503" in error:
                delay = 20
            else:
                raise

            if attempt == 2:
                raise

            print(
                f"  {metric_name}: retrying in {delay}s "
                f"(attempt {attempt + 2}/3)"
            )
            await asyncio.sleep(delay)


async def main():
    client = genai.Client(api_key=settings.gemini_api_key)

    instructor_client = instructor.from_genai(
        client,
        model=settings.llm_model,
    )

    ragas_llm = InstructorLLM(
        client=instructor_client,
        model=settings.llm_model,
        provider="google",
    )

    ragas_embeddings = GoogleEmbeddings(
        client=client,
        model=settings.embedding_model,
    )

    metrics = {
        "Faithfulness": Faithfulness(llm=ragas_llm),
        "Answer Relevancy": AnswerRelevancy(
            llm=ragas_llm,
            embeddings=ragas_embeddings,
            strictness=1,
        ),
        "Context Precision": ContextPrecision(llm=ragas_llm),
        "Context Recall": ContextRecall(llm=ragas_llm),
    }

    with SessionLocal() as session:
        tenants = {
            tenant.slug: tenant.id
            for tenant in session.scalars(select(Tenant)).all()
        }

    if not all(case["company"] in tenants for case in CASES):
        raise SystemExit("Required tenants missing. Check database seed.")

    scores = {name: [] for name in metrics}

    print("\nStarting Ragas evaluation...")
    print(f"Model: {settings.llm_model}")
    print(f"Test cases: {len(CASES)}")

    for index, case in enumerate(CASES, start=1):
        tenant_id = tenants[case["company"]]
        question = case["question"]

        print(f"\n[{index}/{len(CASES)}] {case['company']}: {question}")

        retrieved = search(tenant_id, question, limit=5)
        contexts = [item["content"] for item in retrieved]

        result = answer_question(tenant_id, question)
        response = result["answer"]

        print(f"Retrieved contexts: {len(contexts)}")
        print(f"Generated answer: {response}")

        for name, metric in metrics.items():
            try:
                metric_inputs = {
                    "Faithfulness": {
                        "user_input": question,
                        "response": response,
                        "retrieved_contexts": contexts,
                    },
                    "Answer Relevancy": {
                        "user_input": question,
                        "response": response,
                    },
                    "Context Precision": {
                        "user_input": question,
                        "reference": case["reference"],
                        "retrieved_contexts": contexts,
                    },
                    "Context Recall": {
                        "user_input": question,
                        "retrieved_contexts": contexts,
                        "reference": case["reference"],
                    },
                }

                score = await score_with_retry(
                    metric,
                    metric_inputs[name],
                    name,
                )
                value = score.value
                scores[name].append(value)
                print(f"  {name}: {value:.4f}")
                await asyncio.sleep(5)
            except Exception as exc:
                print(f"  {name}: ERROR - {type(exc).__name__}: {exc}")
                await asyncio.sleep(5)

    print("\n========== RAGAS EVALUATION SUMMARY ==========")

    for name, values in scores.items():
        if values:
            average = sum(values) / len(values)
            print(f"{name}: {average:.4f} ({len(values)}/{len(CASES)} successful)")
        else:
            print(f"{name}: No scores")

    print("================================================")


if __name__ == "__main__":
    asyncio.run(main())
