from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    app_database_url: str
    jwt_secret: str
    llm_model: str = "gemini-3.5-flash-lite"
    llm_model: str = "gemini-3.5-flash-lite"
    gemini_api_key: str = ""
    embedding_model: str = "gemini-embedding-001"
    token_minutes: int = 30
    seed_password: str = ""


settings = Settings()





