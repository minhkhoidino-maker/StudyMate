"""Model ranking by name (IDEA-005)."""

from src.ai.model_rank import rank_model, rank_models


def test_known_families_rank_strongest_first() -> None:
    names = ["gpt-4o-mini", "claude-haiku-5-5", "claude-opus-5-5", "gemini-3.5-flash-lite", "gpt-5"]
    assert [o.id for o in rank_models(names)][:2] == ["claude-opus-5-5", "gpt-5"]


def test_newer_version_of_a_family_ranks_higher() -> None:
    assert rank_model("claude-sonnet-5-5") > rank_model("claude-sonnet-4-5")
    assert rank_model("gemini-3.5-flash") > rank_model("gemini-3.5-flash-lite")


def test_non_chat_models_are_left_out() -> None:
    names = [
        "text-embedding-3-small",
        "whisper-1",
        "gpt-3.5-turbo-instruct",
        "llama-3.3-70b-instruct",
    ]
    assert [o.id for o in rank_models(names)] == ["llama-3.3-70b-instruct"]


def test_unknown_model_is_usable_but_last() -> None:
    assert rank_model("brand-new-model") == 40


def test_http_error_reads_a_list_body() -> None:
    """Gemini's OpenAI-compatible endpoint returns [{"error": {...}}] (found by run_models)."""
    from src.ai.openai_compat import _http_error

    class Reply:
        status_code = 503

        def json(self) -> list:
            return [{"error": {"code": 503, "message": "The model is overloaded."}}]

    assert _http_error("gemini", Reply()) == "gemini error 503: The model is overloaded."
