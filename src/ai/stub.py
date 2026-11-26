"""Offline provider for tests, CI and working without an API key (LLM_PROVIDER=stub).

- generate_text: returns a fixed, clearly labelled placeholder built from the input.
- generate_json: returns a registered fixture for that schema, otherwise raises
  LLMError("LLM_UNAVAILABLE"), which exercises every fallback path.
- embed: returns None, so retrieval uses keyword search only.

Tests register fixtures:
    StubClient.register(RouteDecision, lambda system, user: RouteDecision(...))
"""

import re
from collections.abc import Callable, Iterator

from pydantic import BaseModel

from src.ai.llm import LLMClient, LLMError

Fixture = Callable[[str, str], BaseModel]
_SOURCE = re.compile(r'<source id="\d+" file="([^"]*)" page="(\d+)">\n(.*?)\n</source>', re.S)
_SENTENCE = re.compile(r"(?<=[.!?])\s")


class StubClient(LLMClient):
    name = "stub"
    fixtures: dict[str, Fixture] = {}

    @classmethod
    def register(cls, schema: type[BaseModel], fixture: Fixture) -> None:
        """Make generate_json(schema=...) return fixture(system, user)."""
        cls.fixtures[schema.__name__] = fixture

    @classmethod
    def clear(cls) -> None:
        cls.fixtures = {}

    def _raw_text(self, system: str, user: str, json_mode: bool) -> str:
        if json_mode:
            raise LLMError("LLM_UNAVAILABLE", "stub provider has no JSON output")
        sources = _SOURCE.findall(user)
        if sources:  # offline "answer": the first sentence of each passage, cited
            lines = [
                f"- {_SENTENCE.split(text.strip(), maxsplit=1)[0][:200]} [{name}, p. {page}]"
                for name, page, text in sources[:3]
            ]
            return "[stub AI] From your files:\n" + "\n".join(lines)
        question = user.strip().splitlines()[-1][:120] if user.strip() else ""
        return f"[stub AI] (offline, no AI key) {question}"

    def _raw_stream(self, system: str, user: str) -> Iterator[str]:
        """The placeholder answer word by word, so tests exercise the chat stream."""
        yield from re.findall(r"\S+\s*", self._raw_text(system, user, json_mode=False))

    def read_image(self, system: str, image: bytes, mime_type: str, schema):  # type: ignore[override]
        # tests register a fixture for the schema; the fixture gets the mime type as `user`
        return self.generate_json(system, mime_type, schema)

    def generate_json(self, system: str, user: str, schema):  # type: ignore[override]
        fixture = self.fixtures.get(schema.__name__)
        if fixture is None:
            self.calls += 1
            raise LLMError("LLM_UNAVAILABLE", f"stub has no fixture for {schema.__name__}")
        self.calls += 1
        return schema.model_validate(fixture(system, user).model_dump())
