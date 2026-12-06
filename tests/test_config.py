import pytest

from rentguard.config import Settings


def test_gemini_defaults(monkeypatch) -> None:
    for name in (
        "MODEL_NAME",
        "EXTRACTION_THINKING_LEVEL",
        "INVESTIGATOR_THINKING_LEVEL",
        "CRITIC_THINKING_LEVEL",
    ):
        monkeypatch.delenv(name, raising=False)

    settings = Settings.from_env()

    assert settings.model_name == "gemini-3.8-flash"
    assert settings.extraction_thinking_level == "LOW"
    assert settings.investigator_thinking_level == "MEDIUM"
    assert settings.critic_thinking_level == "HIGH"


def test_invalid_thinking_level_is_rejected(monkeypatch) -> None:
    monkeypatch.setenv("CRITIC_THINKING_LEVEL", "minimal")
    with pytest.raises(ValueError, match="CRITIC_THINKING_LEVEL"):
        Settings.from_env()
