from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "CloudSage"
    app_env: str = "development"
    aws_region: str = "us-east-1"
    aws_profile: str | None = None
    cost_cache_ttl_seconds: int = 3600
    database_url: str = (
        "postgresql+psycopg://cloudsage:cloudsage_local_dev@127.0.0.1:5432/cloudsage"
    )

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()
