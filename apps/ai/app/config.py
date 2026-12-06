from functools import lru_cache
from pathlib import Path
from typing import Annotated

from pydantic import Field, StringConstraints
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent  # apps/ai
CONTEXT_MARGIN_TOKENS = 256
OllamaModelName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]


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
    service_jwt_private_key_path: Path = BASE_DIR / "keys" / "ai_private.pem"
    service_jwt_issuer: str = "kitchenops-ai"
    service_jwt_audience: str = "kitchenops-api"
    service_jwt_ttl_seconds: int = Field(default=60, gt=0, le=300)
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_embed_model: str = "qwen3-embedding:0.6b"
    ollama_chat_model: OllamaModelName = "qwen3.5:9b"
    ollama_num_ctx: int = Field(default=8192, gt=CONTEXT_MARGIN_TOKENS)
    agent_database_url: str
    api_base_url: str = "http://127.0.0.1:8000"
    api_timeout_seconds: float = Field(default=10.0, gt=0)
    api_max_attempts: int = Field(default=3, ge=1, le=5)


@lru_cache
def get_settings() -> Settings:
    return Settings()
