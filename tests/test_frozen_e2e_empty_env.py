"""E2E-05: an empty `KEY=` in .env means "use the default" for the smart tier settings."""

from src.core.config import Settings


def test_empty_hard_settings_use_defaults(monkeypatch):
    monkeypatch.setenv("HARD_LLM_MODEL", "")
    monkeypatch.setenv("HARD_LLM_TOKEN_CAP", "")
    monkeypatch.setenv("HARD_LLM_BASE_URL", "  ")
    s = Settings(_env_file=None)
    assert s.HARD_LLM_MODEL == "claude-sonnet-5-5"
    assert s.HARD_LLM_TOKEN_CAP == 0
    assert s.HARD_LLM_BASE_URL == "https://api.anthropic.com/v1"


def test_set_hard_settings_are_kept(monkeypatch):
    monkeypatch.setenv("HARD_LLM_MODEL", "claude-opus-x")
    monkeypatch.setenv("HARD_LLM_TOKEN_CAP", "5000")
    s = Settings(_env_file=None)
    assert s.HARD_LLM_MODEL == "claude-opus-x"
    assert s.HARD_LLM_TOKEN_CAP == 5000
