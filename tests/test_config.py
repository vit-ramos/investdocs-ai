from pathlib import Path

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings

ROOT = Path(__file__).resolve().parent.parent


def test_defaults(monkeypatch):
    monkeypatch.chdir(ROOT / "tests")  # avoid picking up a local .env
    settings = Settings()
    assert settings.embedding_dim == 1536
    assert settings.langfuse_enabled is False
    assert settings.log_level == "INFO"
    assert settings.openai_api_key.get_secret_value() == ""
    assert settings.byok_allowed_models["openai"][0] == settings.openai_model
    assert settings.byok_allowed_models["openrouter"][0] == settings.openrouter_model
    assert settings.byok_allowed_models["gemini"][0] == settings.gemini_model


def test_env_overrides(monkeypatch):
    monkeypatch.setenv("OPENAI_MODEL", "some-model")
    monkeypatch.setenv("EMBEDDING_DIM", "768")
    monkeypatch.setenv("LANGFUSE_ENABLED", "true")
    monkeypatch.setenv("OPENAI_API_KEY", "sk-test")
    settings = Settings()
    assert settings.openai_model == "some-model"
    assert settings.embedding_dim == 768
    assert settings.langfuse_enabled is True
    assert settings.openai_api_key.get_secret_value() == "sk-test"
    assert "sk-test" not in repr(settings)


def test_invalid_log_level(monkeypatch):
    monkeypatch.setenv("LOG_LEVEL", "LOUD")
    with pytest.raises(ValidationError):
        Settings()


def test_get_settings_is_cached():
    assert get_settings() is get_settings()


def test_env_example_lists_all_settings():
    example = (ROOT / ".env.example").read_text()
    keys = {
        line.split("=", 1)[0].strip()
        for line in example.splitlines()
        if line.strip() and not line.startswith("#")
    }
    expected = {name.upper() for name in Settings.model_fields}
    assert expected <= keys, f"missing in .env.example: {expected - keys}"
