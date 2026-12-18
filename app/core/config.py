"""Application settings, loaded from environment variables and `.env`."""

from functools import lru_cache
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    # Database
    database_url: str = "postgresql+asyncpg://investdocs:investdocs@localhost:5432/investdocs"

    # OpenAI
    openai_api_key: SecretStr = SecretStr("")
    openai_model: str = "gpt-4o-mini"
    embedding_model: str = "text-embedding-3-small"
    embedding_dim: int = Field(default=1536, gt=0)

    # Retrieval
    retrieval_top_k: int = Field(default=8, ge=1, le=50)
    # Refuse when the best retrieval/rerank score is below this (0 = disabled; calibrate in T17)
    min_evidence_score: float = Field(default=0.0, ge=0.0)

    # Reranking
    reranker: Literal["none", "bge", "cohere"] = "none"
    reranker_model: str = "BAAI/bge-reranker-base"
    cohere_api_key: SecretStr = SecretStr("")
    cohere_rerank_model: str = "rerank-multilingual-v3.0"

    # Agent
    agent_mode: Literal["graph", "simple"] = "graph"
    agent_max_steps: int = Field(default=5, ge=1, le=20)

    # Langfuse
    langfuse_enabled: bool = False
    langfuse_public_key: str = ""
    langfuse_secret_key: SecretStr = SecretStr("")
    langfuse_host: str = "https://cloud.langfuse.com"

    # API
    app_env: Literal["development", "production"] = "development"
    admin_api_key: SecretStr = SecretStr("change-me")
    ask_rate_limit: str = Field(default="10/minute", pattern=r"^[1-9][0-9]{0,8}/minute$")
    trust_railway_proxy: bool = False
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"


@lru_cache
def get_settings() -> Settings:
    return Settings()
