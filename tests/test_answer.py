from types import SimpleNamespace
from uuid import uuid4

from app.rag import answer


SOURCES = [
    {
        "title": "Refund Policy",
        "page": 1,
        "content": "Refunds are allowed within 7 days of delivery."
    },
    {
        "title": "Shipping Policy",
        "page": 2,
        "content": "Orders are delivered within 5 business days."
    }
]


class FakeModels:
    def __init__(self, parsed):
        self.parsed = parsed

    def generate_content(self, **kwargs):
        return SimpleNamespace(parsed=self.parsed)


class FakeClient:
    def __init__(self, parsed):
        self.models = FakeModels(parsed)


def test_valid_answer_returns_citation(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args: SOURCES)
    monkeypatch.setattr(
        answer.genai,
        "Client",
        lambda **kwargs: FakeClient(
            SimpleNamespace(
                found=True,
                answer="Refunds are allowed within 7 days.",
                source_numbers=[1]
            )
        )
    )

    result = answer.answer_question(uuid4(), "What is the refund period?")

    assert result["answer"] == "Refunds are allowed within 7 days."
    assert result["citations"][0]["title"] == "Refund Policy"
    assert result["citations"][0]["page"] == 1


def test_invalid_citation_returns_unknown(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args: SOURCES)
    monkeypatch.setattr(
        answer.genai,
        "Client",
        lambda **kwargs: FakeClient(
            SimpleNamespace(
                found=True,
                answer="Refunds are allowed within 30 days.",
                source_numbers=[99]
            )
        )
    )

    result = answer.answer_question(uuid4(), "What is the refund period?")

    assert result == answer.UNKNOWN


def test_no_sources_returns_unknown(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args: [])

    result = answer.answer_question(uuid4(), "What is the refund policy?")

    assert result == answer.UNKNOWN


def test_not_found_returns_unknown(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args: SOURCES)
    monkeypatch.setattr(
        answer.genai,
        "Client",
        lambda **kwargs: FakeClient(
            SimpleNamespace(
                found=False,
                answer="",
                source_numbers=[]
            )
        )
    )

    result = answer.answer_question(uuid4(), "Unknown question")

    assert result == answer.UNKNOWN


def test_answer_and_citation_redact_pii(monkeypatch):
    sources = [{
        "title": "Contact Policy",
        "page": 1,
        "content": "Contact support at person@example.com or 9876543210."
    }]
    monkeypatch.setattr(answer, "search", lambda *args: sources)
    monkeypatch.setattr(
        answer.genai,
        "Client",
        lambda **kwargs: FakeClient(
            SimpleNamespace(
                found=True,
                answer="Email person@example.com or call 9876543210.",
                source_numbers=[1]
            )
        )
    )

    result = answer.answer_question(uuid4(), "How can I contact support?")

    assert "[EMAIL]" in result["answer"]
    assert "[PHONE]" in result["answer"]
    assert "[EMAIL]" in result["citations"][0]["snippet"]
    assert "[PHONE]" in result["citations"][0]["snippet"]
    assert "person@example.com" not in result["answer"]
    assert "9876543210" not in result["answer"]
