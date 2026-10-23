from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # apps/ai


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    database_url: str
    jwt_public_key_path: Path = BASE_DIR / "keys" / "jwt-public.pem"
    jwt_issuer: str = "kitchenops-api"
    jwt_audience: str = "kitchenops-ai"


@lru_cache
def get_settings() -> Settings:
    return Settings()
