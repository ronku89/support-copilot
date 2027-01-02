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
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: SOURCES)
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
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: SOURCES)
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
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: [])

    result = answer.answer_question(uuid4(), "What is the refund policy?")

    assert result == answer.UNKNOWN


def test_not_found_returns_unknown(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: SOURCES)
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
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: sources)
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


POLICY_SOURCE = {
    "title": "Asteron Policy Configuration",
    "page": None,
    "content": (
        "Tenant policy configuration (authoritative): the refund window is "
        "7 days from delivery."
    ),
}


def _capture_llm(monkeypatch, *, found, answer_text, source_numbers):
    captured = {}

    def fake_generate(client, name, **kwargs):
        captured["contents"] = kwargs.get("contents")
        captured["config"] = kwargs.get("config")
        return SimpleNamespace(parsed=SimpleNamespace(
            found=found, answer=answer_text, source_numbers=source_numbers))

    monkeypatch.setattr(answer, "generate", fake_generate)
    monkeypatch.setattr(answer, "create_client", lambda: object())
    return captured


def test_refund_question_adds_tenant_policy_source(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: list(SOURCES))
    monkeypatch.setattr(answer, "_tenant_policy_source", lambda tid: dict(POLICY_SOURCE))
    captured = _capture_llm(monkeypatch, found=True,
                            answer_text="Refunds are allowed within 7 days.",
                            source_numbers=[3])

    result = answer.answer_question(uuid4(), "What is the refund window?")

    assert POLICY_SOURCE["content"] in captured["contents"]
    assert result["citations"][0]["title"] == POLICY_SOURCE["title"]
    assert result["citations"][0]["page"] is None


def test_unrelated_question_does_not_add_tenant_policy_source(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: list(SOURCES))
    calls = []
    monkeypatch.setattr(answer, "_tenant_policy_source",
                        lambda tid: calls.append(tid) or dict(POLICY_SOURCE))
    captured = _capture_llm(monkeypatch, found=True,
                            answer_text="Orders are delivered within 5 business days.",
                            source_numbers=[2])

    result = answer.answer_question(uuid4(), "How long does shipping take?")

    assert calls == []
    assert POLICY_SOURCE["content"] not in captured["contents"]
    assert result["citations"][0]["title"] == "Shipping Policy"


def test_system_prompt_states_policy_configuration_precedence(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: list(SOURCES))
    monkeypatch.setattr(answer, "_tenant_policy_source", lambda tid: dict(POLICY_SOURCE))
    captured = _capture_llm(monkeypatch, found=True,
                            answer_text="Refunds are allowed within 7 days.",
                            source_numbers=[1])

    answer.answer_question(uuid4(), "What is the refund window?")

    system_instruction = captured["config"].system_instruction
    assert "authoritative" in system_instruction.lower()
    assert "conflict" in system_instruction.lower()


def test_conflicting_document_and_config_both_present_with_config_authoritative(monkeypatch):
    conflicting_doc = {
        "title": "Refund Policy",
        "page": 1,
        "content": "Refunds are allowed within 30 days of delivery.",
    }
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: [conflicting_doc])
    monkeypatch.setattr(answer, "_tenant_policy_source", lambda tid: dict(POLICY_SOURCE))
    captured = _capture_llm(monkeypatch, found=True,
                            answer_text="Refunds are allowed within 7 days.",
                            source_numbers=[1, 2])

    result = answer.answer_question(uuid4(), "What is the refund window?")

    assert "30 days" in captured["contents"]
    assert POLICY_SOURCE["content"] in captured["contents"]
    assert "authoritative" in POLICY_SOURCE["content"].lower()
    assert [c["title"] for c in result["citations"]] == [
        "Refund Policy", POLICY_SOURCE["title"]]


def test_missing_policy_configuration_does_not_invent_refund_window(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: [])
    monkeypatch.setattr(answer, "_tenant_policy_source", lambda tid: None)

    result = answer.answer_question(uuid4(), "What is the refund window?")

    assert result == answer.UNKNOWN



def test_extract_window_days_digits():
    assert answer._extract_window_days("Refunds within 7 days.") == 7
    assert answer._extract_window_days("Valid for 30 calendar days.") == 30


def test_extract_window_days_words():
    assert answer._extract_window_days("Refunds within seven days.") == 7
    assert answer._extract_window_days("Valid for thirty days.") == 30


def test_extract_window_days_none():
    assert answer._extract_window_days("Refunds are available.") is None
    assert answer._extract_window_days("") is None


def test_enforce_refund_window_matching_digit():
    assert answer._enforce_refund_window("Within 7 days.", 7) == "Within 7 days."


def test_enforce_refund_window_matching_word():
    assert answer._enforce_refund_window("Within seven days.", 7) == "Within seven days."


def test_enforce_refund_window_mismatch_digit():
    assert answer._enforce_refund_window("Within 30 days.", 7) is None


def test_enforce_refund_window_mismatch_word():
    assert answer._enforce_refund_window("Within thirty days.", 7) is None


def test_enforce_refund_window_no_window_in_answer():
    # Answer without a window mention must not be rejected.
    assert answer._enforce_refund_window("Refunds are available.", 7) == "Refunds are available."


def test_enforce_refund_window_none_expected():
    # No tenant config -> no enforcement.
    assert answer._enforce_refund_window("Within 30 days.", None) == "Within 30 days."


def test_answer_question_rejects_wrong_refund_window(monkeypatch):
    monkeypatch.setattr(answer, "search", lambda *args, **kwargs: list(SOURCES))
    monkeypatch.setattr(answer, "_tenant_policy_source", lambda tid: dict(POLICY_SOURCE))
    _capture_llm(monkeypatch, found=True,
                 answer_text="Refunds are allowed within 30 days.",
                 source_numbers=[1])
    # Mock tenant lookup to return a tenant with 7-day window
    class _T:
        refund_window_days = 7
    monkeypatch.setattr(answer, "Tenant", object)
    with monkeypatch.context() as m:
        m.setattr(answer, "tenant_session", lambda tid: _FakeSession(_T()))
        result = answer.answer_question(uuid4(), "What is the refund window?")
    assert result == answer.UNKNOWN


class _FakeSession:
    def __init__(self, tenant):
        self._tenant = tenant
    def __enter__(self):
        return self
    def __exit__(self, *a):
        return False
    def get(self, model, tid):
        return self._tenant
