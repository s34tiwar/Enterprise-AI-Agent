from functools import lru_cache
from pathlib import Path
from typing import Literal, Self

from pydantic import Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    environment: Literal["local", "test", "production"] = "local"

    llm_provider: Literal["ollama", "openai"] = "ollama"
    ollama_base_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "qwen3.5:2b"
    ollama_keep_alive: str = "5m"
    llm_queue_wait_seconds: float = Field(default=2, ge=0, le=60)
    query_cache_entries: int = Field(default=0, ge=0, le=1024)
    query_cache_ttl_seconds: float = Field(default=60, gt=0, le=600)
    llm_temperature: float = Field(default=0.2, ge=0, le=2)
    llm_context_window: int = Field(default=4096, gt=0)
    llm_max_output_tokens: int = Field(default=500, gt=0)
    llm_timeout_seconds: float = Field(default=30.0, gt=0)
    llm_max_retries: int = Field(default=2, ge=0, le=10)
    llm_retry_base_delay_seconds: float = Field(default=0.25, ge=0, le=30)
    llm_max_tool_steps: int = Field(default=4, ge=1, le=10)

    openai_api_key: SecretStr | None = None
    openai_model: str = "gpt-6-luna"
    openai_timeout_seconds: float = Field(default=30.0, gt=0)
    openai_max_retries: int = Field(default=2, ge=0, le=10)

    ingestion_max_file_bytes: int = Field(default=5 * 1024 * 1024, gt=0)
    ingestion_default_chunk_size: int = Field(default=1000, gt=0)
    ingestion_default_chunk_overlap: int = Field(default=100, ge=0)
    ingestion_chunk_directory: Path = Path("data/chunks")

    embedding_model_name: str = "sentence-transformers/all-MiniLM-L6-v2"
    embedding_model_revision: str = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"
    embedding_batch_size: int = Field(default=32, gt=0)
    embedding_device: str = "cpu"
    qdrant_path: Path = Path("data/qdrant")
    qdrant_collection_name: str = Field(default="enterprise_chunks", min_length=1)
    retrieval_global_tenant_id: str = Field(default="GLOBAL", min_length=1)
    rag_default_top_k: int = Field(default=3, ge=1, le=20)
    rag_max_top_k: int = Field(default=10, ge=1, le=50)
    rag_context_token_budget: int = Field(default=1800, ge=100)
    rag_min_relevance_score: float = Field(default=0.4, ge=-1, le=1)

    agent_planner_mode: Literal["rules", "llm"] = "rules"
    agent_max_subqueries: int = Field(default=5, ge=1, le=10)
    agent_max_tool_calls: int = Field(default=8, ge=1, le=20)
    agent_total_deadline_seconds: float = Field(default=20, gt=0, le=120)
    agent_phase5_fallback_enabled: bool = True
    agent_retrieval_mode: Literal["semantic", "hybrid", "hybrid_rerank"] = "hybrid_rerank"
    hybrid_candidate_depth: int = Field(default=10, ge=1, le=100)
    hybrid_rrf_k: int = Field(default=60, ge=1, le=1000)
    reranker_enabled: bool = True
    reranker_model_name: str = "cross-encoder/ms-marco-MiniLM-L6-v2"
    reranker_model_revision: str = "ce0834f22110de6d9222af7a7a03628121708969"
    reranker_candidate_limit: int = Field(default=10, ge=1, le=100)
    reranker_batch_size: int = Field(default=16, ge=1, le=128)

    auth_secret_key: SecretStr = SecretStr("local-demo-secret-change-before-deployment")
    auth_issuer: str = "enterprise-ai-agent"
    auth_audience: str = "enterprise-ai-agent-api"
    auth_access_token_minutes: int = Field(default=30, ge=1, le=1440)
    auth_password_iterations: int = Field(default=200_000, ge=100_000)

    @model_validator(mode="after")
    def validate_ingestion_chunk_defaults(self) -> Self:
        if self.ingestion_default_chunk_overlap >= self.ingestion_default_chunk_size:
            raise ValueError(
                "ingestion_default_chunk_overlap must be smaller than chunk size"
            )
        if self.rag_default_top_k > self.rag_max_top_k:
            raise ValueError("rag_default_top_k cannot exceed rag_max_top_k")
        if self.agent_max_tool_calls < self.agent_max_subqueries:
            raise ValueError("agent_max_tool_calls cannot be smaller than max subqueries")
        if (
            self.environment == "production"
            and self.auth_secret_key.get_secret_value()
            == "local-demo-secret-change-before-deployment"
        ):
            raise ValueError("production requires an explicit AUTH_SECRET_KEY")
        if len(self.auth_secret_key.get_secret_value()) < 32:
            raise ValueError("AUTH_SECRET_KEY must contain at least 32 characters")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
