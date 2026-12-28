from google import genai
from google.genai import types

from app.core.config import settings


def embed(texts: list[str], task_type: str = "RETRIEVAL_DOCUMENT") -> list[list[float]]:
    client = genai.Client(api_key=settings.gemini_api_key)
    config = types.EmbedContentConfig(task_type=task_type, output_dimensionality=768)
    vectors = []
    for i in range(0, len(texts), 100):
        result = client.models.embed_content(
            model=settings.embedding_model, contents=texts[i:i + 100], config=config)
        vectors.extend(e.values for e in result.embeddings)
    return vectors
