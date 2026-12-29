from types import SimpleNamespace

from google.genai import errors

from app.rag import embeddings


def test_embedding_retries_transient_api_error(monkeypatch):
    calls = []
    sleeps = []

    class FakeModels:
        def embed_content(self, **kwargs):
            calls.append(kwargs)
            if len(calls) == 1:
                raise errors.ServerError(503, {"error": {"message": "busy"}})
            return SimpleNamespace(
                embeddings=[SimpleNamespace(values=[0.1] * 768)]
            )

    monkeypatch.setattr(
        embeddings, "create_client",
        lambda: SimpleNamespace(models=FakeModels())
    )
    monkeypatch.setattr(embeddings.time, "sleep", sleeps.append)

    result = embeddings.embed(["test text"])

    assert len(calls) == 2
    assert sleeps == [1]
    assert len(result) == 1
    assert len(result[0]) == 768


def test_embedding_does_not_retry_non_retryable_error(monkeypatch):
    calls = []

    class FakeModels:
        def embed_content(self, **kwargs):
            calls.append(kwargs)
            raise errors.APIError(400, {"error": {"message": "bad request"}})

    monkeypatch.setattr(
        embeddings, "create_client",
        lambda: SimpleNamespace(models=FakeModels())
    )
    monkeypatch.setattr(
        embeddings.time, "sleep",
        lambda _: (_ for _ in ()).throw(AssertionError("Unexpected retry"))
    )

    try:
        embeddings.embed(["test text"])
        assert False, "Expected APIError"
    except errors.APIError as exc:
        assert exc.code == 400

    assert len(calls) == 1
