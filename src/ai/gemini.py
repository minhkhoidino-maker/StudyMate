"""Google Gemini provider (google-genai SDK). Set LLM_PROVIDER=gemini and GEMINI_API_KEY in .env."""

import time
from collections.abc import Iterator

from google import genai
from google.genai import errors, types

from src.ai.llm import LLMClient, LLMError
from src.core.config import get_settings

OVERLOADED = (500, 502, 503, 504)  # "high demand" / gateway hiccup: usually gone within seconds
OVERLOAD_PAUSE_S = 2.0


def _api_error(exc: errors.APIError) -> str:
    """Code plus Google's own explanation, e.g. a retired model and its replacement."""
    detail = " ".join(str(exc.message or "").split())[:200]
    return f"Gemini error {exc.code}: {detail}" if detail else f"Gemini error {exc.code}"


class GeminiClient(LLMClient):
    name = "gemini"

    def __init__(self) -> None:
        super().__init__()
        settings = get_settings()
        if not settings.GEMINI_API_KEY:
            raise LLMError("LLM_UNAVAILABLE", "GEMINI_API_KEY is not set in .env")
        self._settings = settings
        self._client = genai.Client(
            api_key=settings.GEMINI_API_KEY,
            http_options=types.HttpOptions(timeout=int(settings.LLM_TIMEOUT_S * 1000)),
        )

    def _generate(self, contents, config: types.GenerateContentConfig) -> str:
        """One generate call; a temporary overload (500/503) is retried once after a pause."""
        for attempt in range(2):
            try:
                response = self._client.models.generate_content(
                    model=self._settings.GEMINI_CHAT_MODEL, contents=contents, config=config
                )
                break
            except errors.APIError as exc:
                if exc.code in OVERLOADED and attempt == 0:
                    time.sleep(OVERLOAD_PAUSE_S)
                    continue
                raise LLMError("LLM_UNAVAILABLE", _api_error(exc)) from exc
            except Exception as exc:  # network errors, timeouts
                raise LLMError(
                    "LLM_UNAVAILABLE", f"Gemini unreachable: {type(exc).__name__}"
                ) from exc
        meta = getattr(response, "usage_metadata", None)
        if meta is not None:  # SET-05
            self.add_usage(meta.prompt_token_count, meta.candidates_token_count)
        if not response.text:
            raise LLMError("LLM_BAD_OUTPUT", "Gemini returned an empty answer (maybe blocked)")
        return response.text

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        config = types.GenerateContentConfig(
            system_instruction=system,
            temperature=0.2,
            response_mime_type="application/json" if json_mode else "text/plain",
        )
        return self._generate(user, config)

    def _raw_stream(self, system: str, user: str) -> Iterator[str]:
        """The answer piece by piece (generate_content_stream, ADR 0014)."""
        config = types.GenerateContentConfig(
            system_instruction=system, temperature=0.2, response_mime_type="text/plain"
        )
        meta = None
        try:
            stream = self._client.models.generate_content_stream(
                model=self._settings.GEMINI_CHAT_MODEL, contents=user, config=config
            )
            for chunk in stream:
                meta = getattr(chunk, "usage_metadata", None) or meta  # totals so far
                if chunk.text:
                    yield chunk.text
        except errors.APIError as exc:
            raise LLMError("LLM_UNAVAILABLE", _api_error(exc)) from exc
        except LLMError:
            raise
        except Exception as exc:  # network errors, timeouts
            raise LLMError("LLM_UNAVAILABLE", f"Gemini unreachable: {type(exc).__name__}") from exc
        finally:
            if meta is not None:  # SET-05
                self.add_usage(meta.prompt_token_count, meta.candidates_token_count)

    def _raw_image(self, system: str, image: bytes, mime_type: str) -> str:
        config = types.GenerateContentConfig(
            system_instruction=system, temperature=0.0, response_mime_type="application/json"
        )
        contents = [types.Part.from_bytes(data=image, mime_type=mime_type), "Read this image."]
        return self._generate(contents, config)

    def _raw_embed(self, texts: list[str]) -> list[list[float]] | None:
        try:
            response = self._client.models.embed_content(
                model=self._settings.GEMINI_EMBED_MODEL, contents=texts
            )
        except Exception as exc:
            raise LLMError("LLM_UNAVAILABLE", f"Gemini embedding failed: {exc}") from exc
        return [list(e.values) for e in response.embeddings]
