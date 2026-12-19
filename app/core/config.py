"""Application settings, loaded from environment variables and `.env`."""

from functools import lru_cache
from typing import Annotated, Literal

from pydantic import Field, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

ChatProvider = Literal["openai", "openrouter", "gemini"]
ModelName = Annotated[str, Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]{0,149}$")]
DEFAULT_GEMINI_MODEL = "gemini-3.5-flash-lite"
DEFAULT_OPENROUTER_MODEL = "nvidia/nemotron-3.5-super-vl:free"


def default_byok_models() -> dict[ChatProvider, list[ModelName]]:
    return {
        "openai": ["gpt-4o-mini", "gpt-4.1-mini"],
        "openrouter": [DEFAULT_OPENROUTER_MODEL, "openai/gpt-oss-120b"],
        "gemini": [DEFAULT_GEMINI_MODEL, "gemini-3.8-flash"],
    }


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

    # Provider selection (independent: e.g. chat on OpenRouter + embeddings on Gemini)
    llm_provider: ChatProvider = "openai"
    embedding_provider: Literal["openai", "gemini", "local"] = "openai"

    # OpenRouter (free `:free` models; no embeddings used from here)
    openrouter_api_key: SecretStr = SecretStr("")
    openrouter_model: str = DEFAULT_OPENROUTER_MODEL
    openrouter_base_url: str = "https://openrouter.ai/api/v1"
    openrouter_http_referer: str = ""
    openrouter_app_title: str = "InvestDocs AI"

    # Google AI Studio (Gemini, OpenAI-compatible endpoint)
    gemini_api_key: SecretStr = SecretStr("")
    gemini_model: str = DEFAULT_GEMINI_MODEL
    gemini_embedding_model: str = "gemini-embedding-001"
    gemini_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"

    # Local embeddings (extra `local-embed`, fastembed); multilingual, 384 dims -> zero-padded
    local_embedding_model: str = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"

    # Extra/override prices for cost tracing: {"model-prefix": [usd_per_mtok_in, usd_per_mtok_out]}
    llm_prices: dict[str, tuple[float, float]] = Field(default_factory=dict)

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
    demo_daily_limit: int = Field(default=200, ge=0, le=2_147_483_647)
    byok_rate_limit: str = Field(default="30/minute", pattern=r"^[1-9][0-9]{0,8}/minute$")
    byok_allowed_models: dict[ChatProvider, list[ModelName]] = Field(
        default_factory=default_byok_models
    )
    trust_railway_proxy: bool = False
    # Comma-separated origins allowed by CORS (web frontend)
    cors_origins: str = "http://localhost:3000"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
