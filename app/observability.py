import time

from google import genai
from google.genai import errors, types
from langfuse import Langfuse, observe as observe

from app.core.config import settings

RETRYABLE = {429, 500, 503}
GEMINI_TIMEOUT_MS = 30_000


def create_client():
    return genai.Client(
        api_key=settings.gemini_api_key,
        http_options=types.HttpOptions(timeout=GEMINI_TIMEOUT_MS),
    )

langfuse = Langfuse(
    public_key=settings.langfuse_public_key,
    secret_key=settings.langfuse_secret_key,
    base_url=settings.langfuse_base_url,
    tracing_enabled=bool(settings.langfuse_public_key),
)


def _generate_once(client, name: str, kwargs: dict):
    with langfuse.start_as_current_observation(
            as_type="generation", name=name, model=kwargs["model"]) as span:
        response = client.models.generate_content(**kwargs)
        usage = getattr(response, "usage_metadata", None)
        if usage:
            span.update(usage_details={
                "input": int(usage.prompt_token_count or 0),
                "output": int(usage.candidates_token_count or 0),
            })
        return response


def generate(client, name: str, **kwargs):
    models = [kwargs["model"], kwargs["model"], settings.llm_fallback_model]
    for attempt, model in enumerate(models):
        try:
            return _generate_once(client, name, {**kwargs, "model": model})
        except errors.APIError as e:
            if e.code not in RETRYABLE or attempt == len(models) - 1:
                raise
            time.sleep(2 ** attempt)
