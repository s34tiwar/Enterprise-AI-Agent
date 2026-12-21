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


def test_ollama_is_default_and_needs_no_api_key() -> None:
    settings = Settings(_env_file=None)

    assert settings.llm_provider == "ollama"
    assert settings.ollama_model == "qwen3.5:2b"
    assert settings.openai_api_key is None
