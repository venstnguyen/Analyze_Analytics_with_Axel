from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Agentic Financial Analyst"
    environment: str = "development"
    database_url: str = "postgresql+asyncpg://analyst:analyst@localhost:5432/financial_analyst"
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()