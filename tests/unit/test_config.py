import pytest
from pydantic import ValidationError

from app.core.config import Settings


def test_settings_validate_environment_configuration() -> None:
    settings = Settings(
        _env_file=None,
        llm_provider="ollama",
        ollama_base_url="http://localhost:11434",
        ollama_model="test-model",
        llm_temperature=0.1,
        llm_context_window=2048,
        llm_max_output_tokens=250,
        llm_timeout_seconds=20,
        llm_max_retries=4,
        llm_retry_base_delay_seconds=0.5,
        llm_max_tool_steps=5,
        openai_api_key="test-key",
        openai_model="future-model",
        openai_timeout_seconds=15,
        openai_max_retries=3,
        ingestion_max_file_bytes=2048,
        ingestion_default_chunk_size=300,
        ingestion_default_chunk_overlap=30,
        ingestion_chunk_directory="local/chunks",
        embedding_model_name="test/embedding-model",
        embedding_model_revision="abc123",
        embedding_batch_size=16,
        embedding_device="cpu",
        qdrant_path="local/qdrant",
        qdrant_collection_name="test_chunks",
        retrieval_global_tenant_id="SHARED",
        rag_default_top_k=2,
        rag_max_top_k=5,
        rag_context_token_budget=900,
        rag_min_relevance_score=0.45,
        agent_planner_mode="rules",
        agent_max_subqueries=4,
        agent_max_tool_calls=7,
        agent_total_deadline_seconds=15,
        agent_retrieval_mode="hybrid_rerank",
        hybrid_candidate_depth=12,
        hybrid_rrf_k=50,
        reranker_enabled=True,
        reranker_model_name="test-reranker",
        reranker_model_revision="revision-1",
        reranker_candidate_limit=8,
        reranker_batch_size=4,
    )

    assert settings.llm_provider == "ollama"
    assert settings.ollama_base_url == "http://localhost:11434"
    assert settings.ollama_model == "test-model"
    assert settings.llm_temperature == 0.1
    assert settings.llm_context_window == 2048
    assert settings.llm_max_output_tokens == 250
    assert settings.llm_timeout_seconds == 20
    assert settings.llm_max_retries == 4
    assert settings.llm_retry_base_delay_seconds == 0.5
    assert settings.llm_max_tool_steps == 5
    assert settings.openai_model == "future-model"
    assert settings.openai_timeout_seconds == 15
    assert settings.openai_max_retries == 3
    assert settings.openai_api_key is not None
    assert settings.openai_api_key.get_secret_value() == "test-key"
    assert "test-key" not in repr(settings)
    assert settings.ingestion_max_file_bytes == 2048
    assert settings.ingestion_default_chunk_size == 300
    assert settings.ingestion_default_chunk_overlap == 30
    assert str(settings.ingestion_chunk_directory) == "local/chunks"
    assert settings.embedding_model_name == "test/embedding-model"
    assert settings.embedding_model_revision == "abc123"
    assert settings.embedding_batch_size == 16
    assert settings.embedding_device == "cpu"
    assert str(settings.qdrant_path) == "local/qdrant"
    assert settings.qdrant_collection_name == "test_chunks"
    assert settings.retrieval_global_tenant_id == "SHARED"
    assert settings.rag_default_top_k == 2
    assert settings.rag_max_top_k == 5
    assert settings.rag_context_token_budget == 900
    assert settings.rag_min_relevance_score == 0.45
    assert settings.agent_max_subqueries == 4
    assert settings.agent_max_tool_calls == 7
    assert settings.agent_total_deadline_seconds == 15
    assert settings.agent_retrieval_mode == "hybrid_rerank"
    assert settings.hybrid_candidate_depth == 12
    assert settings.hybrid_rrf_k == 50
    assert settings.reranker_model_name == "test-reranker"
    assert settings.reranker_model_revision == "revision-1"


def test_ollama_is_default_and_needs_no_api_key() -> None:
    settings = Settings(_env_file=None)

    assert settings.llm_provider == "ollama"
    assert settings.ollama_model == "qwen3.5:2b"
    assert settings.openai_api_key is None


def test_invalid_default_ingestion_overlap_is_rejected() -> None:
    with pytest.raises(ValidationError, match="smaller"):
        Settings(
            _env_file=None,
            ingestion_default_chunk_size=100,
            ingestion_default_chunk_overlap=100,
        )


def test_invalid_rag_top_k_defaults_are_rejected() -> None:
    with pytest.raises(ValidationError, match="cannot exceed"):
        Settings(_env_file=None, rag_default_top_k=6, rag_max_top_k=5)


def test_short_authentication_secret_is_rejected() -> None:
    with pytest.raises(ValidationError, match="32 characters"):
        Settings(_env_file=None, auth_secret_key="too-short")
