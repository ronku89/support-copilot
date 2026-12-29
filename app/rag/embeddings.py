import time

from google.genai import errors, types

from app.core.config import settings
from app.observability import RETRYABLE, create_client


def embed(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    client = create_client()
    config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=768)
    vectors = []

    for i in range(0, len(texts), 100):
        batch = texts[i:i + 100]

        for attempt in range(3):
            try:
                result = client.models.embed_content(
                    model=settings.embedding_model,
                    contents=batch,
                    config=config,
                )
                vectors.extend(e.values for e in result.embeddings)
                break
            except errors.APIError as exc:
                if exc.code not in RETRYABLE or attempt == 2:
                    raise
                time.sleep(2 ** attempt)

    return vectors
