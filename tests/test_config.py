import pytest

from rentguard.config import Settings


def test_gemini_defaults(monkeypatch) -> None:
    for name in (
        "MODEL_NAME",
        "EXTRACTION_THINKING_LEVEL",
        "INVESTIGATOR_THINKING_LEVEL",
        "CRITIC_THINKING_LEVEL",
        "EMBEDDING_LOCATION",
        "EXTRACTION_TIMEOUT_SECONDS",
        "FALLBACK_EXTRACTION_TIMEOUT_SECONDS",
        "AGENT_TIMEOUT_SECONDS",
        "PIPELINE_TIMEOUT_SECONDS",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings.from_env()

    assert settings.model_name == "gemini-3.8-flash"
    assert settings.extraction_thinking_level == "LOW"
    assert settings.investigator_thinking_level == "MEDIUM"
    assert settings.critic_thinking_level == "HIGH"
    assert settings.embedding_location == "us-central1"
    assert settings.extraction_timeout_seconds == 70
    assert settings.fallback_extraction_timeout_seconds == 25
    assert settings.agent_timeout_seconds == 180
    assert settings.pipeline_timeout_seconds == 270


def test_invalid_thinking_level_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("CRITIC_THINKING_LEVEL", "minimal")
    with pytest.raises(ValueError, match="CRITIC_THINKING_LEVEL"):
        Settings.from_env()


def test_empty_embedding_location_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("EMBEDDING_LOCATION", "  ")
    with pytest.raises(ValueError, match="EMBEDDING_LOCATION"):
        Settings.from_env()


def test_nonpositive_timeout_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("EXTRACTION_TIMEOUT_SECONDS", "0")
    with pytest.raises(ValueError, match="EXTRACTION_TIMEOUT_SECONDS"):
        Settings.from_env()
