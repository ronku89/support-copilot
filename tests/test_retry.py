from types import SimpleNamespace

from google.genai import errors

from app import observability


def fake_client(used):
    def generate_content(model):
        used.append(model)
        if len(used) < 3:
            raise errors.ServerError(503, {"error": {"message": "busy"}})
        return "ok"

    return SimpleNamespace(models=SimpleNamespace(generate_content=generate_content))


def test_retries_then_uses_fallback(monkeypatch):
    monkeypatch.setattr(observability.time, "sleep", lambda s: None)
    used = []
    result = observability.generate(fake_client(used), "test", model="main")
    assert result == "ok"
    assert used == ["main", "main", observability.settings.llm_fallback_model]
