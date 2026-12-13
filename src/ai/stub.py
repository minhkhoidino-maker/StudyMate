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
_ASSET = re.compile(r'<asset\s+id="(\d+)"\s+title="([^"]*)"', re.S)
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
        if fixture is not None:
            self.calls += 1
            return schema.model_validate(fixture(system, user).model_dump())
        if schema.__name__ == "LectureOutline":
            self.calls += 1
            return self._stub_lecture_outline(user, schema)
        if schema.__name__ == "QuizGameBatch":
            self.calls += 1
            return self._stub_quiz_batch(user, schema)
        if schema.__name__ == "BookOutlinePlan":
            self.calls += 1
            return self._stub_book_outline(user, schema)
        self.calls += 1
        raise LLMError("LLM_UNAVAILABLE", f"stub has no fixture for {schema.__name__}")

    def _stub_lecture_outline(self, user: str, schema):
        """Deterministic offline outline from `<asset id="..." title="...">` tags for tests."""
        found = [(int(aid), title.strip() or f"Asset {aid}") for aid, title in _ASSET.findall(user)]
        if not found:
            raise LLMError("LLM_UNAVAILABLE", "stub lecture outline has no assets")
        lessons = [
            {
                "title": title[:200],
                "objective": f"Understand {title[:120]}",
                "asset_ids": [aid],
                "estimated_minutes": 15,
                "missing_concepts": [],
            }
            for aid, title in found
        ]
        return schema.model_validate(
            {
                "title": "",
                "units": [
                    {
                        "title": found[0][1][:200],
                        "summary": f"Core concepts starting with {found[0][1][:120]}",
                        "lessons": lessons,
                    }
                ],
            }
        )

    def _stub_quiz_batch(self, user: str, schema):
        """Deterministic offline MC/TF quiz questions from `<source id="...">` tags for tests."""
        sources = re.findall(
            r'<source id="(\d+)" file="([^"]*)" page="\d+">\n(.*?)\n</source>', user, re.S
        )
        if not sources:
            raise LLMError("LLM_UNAVAILABLE", "stub quiz batch has no sources")
        m_req = re.search(r"Requested questions[^:]*:\s*(\d+)", user)
        limit = max(1, min(15, int(m_req.group(1)))) if m_req else 15
        questions = []
        for aid_str, title, body in sources:
            aid = int(aid_str)
            lines = [ln.strip() for ln in body.splitlines() if len(ln.strip()) >= 8]
            for line in lines[: max(2, limit // max(1, len(sources)) + 1)]:
                n = len(questions) + 1
                if n % 4 == 0:
                    questions.append(
                        {
                            "type": "true_false",
                            "text": f"Concept check #{n} ({title[:40]}): {line[:120]}",
                            "options": ["true", "false"],
                            "correct_answer": "true",
                            "explanation": f"Grounded in {title}: {line[:120]}",
                            "topic": title[:120],
                            "asset_id": aid,
                        }
                    )
                else:
                    ans = f"Correct concept {n} ({title[:30]})"
                    opts = [
                        ans,
                        f"Distractor A for {n}",
                        f"Distractor B for {n}",
                        f"Distractor C for {n}",
                    ]
                    questions.append(
                        {
                            "type": "multiple_choice",
                            "text": f"Which statement best describes {title[:50]} (item {n})?",
                            "options": opts,
                            "correct_answer": ans,
                            "explanation": f"From {title}: {line[:120]}",
                            "topic": title[:120],
                            "asset_id": aid,
                        }
                    )
                if len(questions) >= limit:
                    break
            if len(questions) >= limit:
                break
        if not questions:
            aid, title, _ = int(sources[0][0]), sources[0][1], sources[0][2]
            questions.append(
                {
                    "type": "true_false",
                    "text": f"Does {title[:60]} cover the primary topic of this study note?",
                    "options": ["true", "false"],
                    "correct_answer": "true",
                    "explanation": f"Verified from {title}.",
                    "topic": title[:120],
                    "asset_id": aid,
                }
            )
        return schema.model_validate({"questions": questions[:limit]})

    def _stub_book_outline(self, user: str, schema):
        """Deterministic offline chapter plan from `[idx] (p.N) ...` block lines for tests."""
        indices = [int(m) for m in re.findall(r"(?m)^\[(\d+)\]\s+", user)]
        if not indices:
            return schema.model_validate(
                {"chapters": [{"title": "Chương 1: Tổng quan", "start_block": 0, "end_block": 0}]}
            )
        last = max(indices)
        if last >= 3:
            mid = last // 2
            chapters = [
                {
                    "title": "Chương 1: Phần mở đầu",
                    "start_block": 0,
                    "end_block": mid,
                    "is_thin_slide": False,
                    "summary": "Các khái niệm đầu tiên trong tài liệu.",
                },
                {
                    "title": "Chương 2: Nội dung chính",
                    "start_block": mid + 1,
                    "end_block": last,
                    "is_thin_slide": True,
                    "summary": "Phần kiến thức trọng tâm và ví dụ.",
                },
            ]
        else:
            chapters = [
                {
                    "title": "Chương 1: Nội dung tài liệu",
                    "start_block": 0,
                    "end_block": last,
                    "is_thin_slide": True,
                    "summary": "Tóm tắt nội dung từ tài liệu tải lên.",
                }
            ]
        return schema.model_validate({"chapters": chapters})
