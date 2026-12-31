from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = "development"
    database_url: str
    app_database_url: str
    langfuse_public_key: str = ""
    langfuse_secret_key: str = ""
    langfuse_base_url: str = "https://cloud.langfuse.com"
    llm_fallback_model: str = "gemini-3.1-flash-lite"
    jwt_secret: str
    redis_url: str = "redis://localhost:6380/0"

    llm_model: str = "gemini-3.5-flash-lite"
    gemini_api_key: str = ""

    embedding_model: str = "gemini-embedding-001"
    reranker_model: str = "ms-marco-MiniLM-L-12-v2"

    token_minutes: int = 30
    trusted_proxy_hops: int = 0
    seed_password: str = ""


settings = Settings()




