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
        if schema.__name__ == "ExamAiBatch":
            self.calls += 1
            return self._stub_exam_batch(user, schema)
        if schema.__name__ == "BookOutlinePlan":
            self.calls += 1
            return self._stub_book_outline(user, schema)
        if schema.__name__ == "BookSupplementBatch":
            self.calls += 1
            return self._stub_book_supplement(user, schema)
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
            r'<source id="(\d+)" file="([^"]*)" page="\d+"([^>]*)>\n(.*?)\n</source>',
            user,
            re.S,
        )
        if not sources:
            raise LLMError("LLM_UNAVAILABLE", "stub quiz batch has no sources")
        m_req = re.search(r"Requested questions[^:]*:\s*(\d+)", user)
        limit = max(1, min(15, int(m_req.group(1)))) if m_req else 15
        is_vi = bool(re.search(r"Target language:\s*Vietnamese", user, re.IGNORECASE))
        heavy = "EXERCISE_HEAVY" in user
        mixed_ex = "MIXED_WITH_EXERCISES" in user
        light_ex = "LIGHT_EXERCISE" in user
        ex_sources = [s for s in sources if 'kind="exercise"' in s[2]]
        th_sources = [s for s in sources if 'kind="exercise"' not in s[2]]
        if ex_sources and (heavy or mixed_ex or light_ex):
            ratio = 1.0 if heavy else (0.65 if mixed_ex else 0.45)
            target_ex = limit if heavy else max(1, round(limit * ratio))
            ordered_sources = (
                [ex_sources[i % len(ex_sources)] for i in range(target_ex)]
                + (
                    [th_sources[i % len(th_sources)] for i in range(limit - target_ex)]
                    if th_sources
                    else ex_sources
                )
            )
        else:
            ordered_sources = sources
        questions = []
        cursors: dict[tuple[str, str], int] = {}
        while len(questions) < limit:
            before = len(questions)
            for aid_str, title, attrs, body in ordered_sources:
                aid = int(aid_str)
                lines = [ln.strip() for ln in body.splitlines() if len(ln.strip()) >= 8]
                idx = cursors.get((aid_str, title), 0)
                if lines and idx >= len(lines) and (heavy or mixed_ex or light_ex):
                    line = lines[idx % len(lines)]
                elif lines:
                    line = lines[idx % len(lines)]
                else:
                    line = title
                cursors[(aid_str, title)] = idx + 1
                n = len(questions) + 1
                is_ex = 'kind="exercise"' in attrs
                if n % 8 == 0:
                    questions.append(
                        {
                            "type": "true_false",
                            "text": (
                                f"Đánh giá các phát biểu về {title[:40]} (#{n}):"
                                if is_vi
                                else f"Evaluate these statements about {title[:40]} (#{n}):"
                            ),
                            "options": (
                                [
                                    f"Nhận định đúng về nội dung {line[:40]}.",
                                    f"Nhận định ngược với điều kiện trong {title[:25]}.",
                                    f"Hệ quả trực tiếp từ bài {title[:25]}.",
                                    f"Nhận định mâu thuẫn với đoạn {line[:40]}.",
                                ]
                                if is_vi
                                else [
                                    f"Core claim A on {line[:40]} is accurate.",
                                    f"Claim B reverses the condition in {title[:25]}.",
                                    f"Claim C follows directly from {title[:25]}.",
                                    f"Claim D contradicts {line[:40]}.",
                                ]
                            ),
                            "correct_answer": "true|false|true|false",
                            "explanation": (
                                f"Dựa trên tài liệu {title}: {line[:120]}"
                                if is_vi
                                else f"Grounded in {title}: {line[:120]}"
                            ),
                            "topic": title[:120],
                            "asset_id": aid,
                        }
                    )
                elif n % 4 == 0:
                    questions.append(
                        {
                            "type": "true_false",
                            "text": (
                                f"Kiểm tra khái niệm #{n} ({title[:40]}): {line[:120]} là đúng."
                                if is_vi
                                else f"Concept check #{n} ({title[:40]}): {line[:120]}"
                            ),
                            "options": ["true", "false"],
                            "correct_answer": "true",
                            "explanation": (
                                f"Dựa trên tài liệu {title}: {line[:120]}"
                                if is_vi
                                else f"Grounded in {title}: {line[:120]}"
                            ),
                            "topic": title[:120],
                            "asset_id": aid,
                        }
                    )
                else:
                    ans = (
                        f"Khái niệm đúng {n} ({title[:30]})"
                        if is_vi
                        else f"Correct concept {n} ({title[:30]})"
                    )
                    opts = (
                        [
                            ans,
                            f"Phương án nhiễu A cho câu {n}",
                            f"Phương án nhiễu B cho câu {n}",
                            f"Phương án nhiễu C cho câu {n}",
                        ]
                        if is_vi
                        else [
                            ans,
                            f"Distractor A for {n}",
                            f"Distractor B for {n}",
                            f"Distractor C for {n}",
                        ]
                    )
                    questions.append(
                        {
                            "type": "multiple_choice",
                            "text": (
                                (
                                    f"Áp dụng công thức trong {title[:40]} (câu {n}): "
                                    "phương án nào đúng?"
                                    if is_ex
                                    else f"Phát biểu nào mô tả đúng về {title[:50]} (câu {n})?"
                                )
                                if is_vi
                                else (
                                    f"Applying the formula in {title[:40]} (item {n}), "
                                    "which result is accurate?"
                                    if is_ex
                                    else f"Which statement best describes {title[:50]} (item {n})?"
                                )
                            ),
                            "options": opts,
                            "correct_answer": ans,
                            "explanation": (
                                f"Theo nội dung {title}: {line[:120]}"
                                if is_vi
                                else f"From {title}: {line[:120]}"
                            ),
                            "topic": title[:120],
                            "asset_id": aid,
                        }
                    )
                if len(questions) >= limit:
                    break
            if len(questions) == before:
                break
        if not questions:
            aid, title, _, _ = (
                int(sources[0][0]),
                sources[0][1],
                sources[0][2],
                sources[0][3],
            )
            questions.append(
                {
                    "type": "true_false",
                    "text": (
                        f"Tài liệu {title[:60]} trình bày nội dung trọng tâm của bài học."
                        if is_vi
                        else f"Does {title[:60]} cover the primary topic of this study note?"
                    ),
                    "options": ["true", "false"],
                    "correct_answer": "true",
                    "explanation": (
                        f"Đã đối chiếu từ tài liệu {title}."
                        if is_vi
                        else f"Verified from {title}."
                    ),
                    "topic": title[:120],
                    "asset_id": aid,
                }
            )
        return schema.model_validate({"questions": questions[:limit]})

    def _stub_exam_batch(self, user: str, schema):
        """Deterministic offline exam questions for ExamAiBatch."""
        sources = re.findall(
            r'<source id="(\d+)" file="([^"]*)" page="\d+"([^>]*)>\n(.*?)\n</source>',
            user,
            re.S,
        )
        if not sources:
            raise LLMError("LLM_UNAVAILABLE", "stub exam batch has no sources")
        asked = {
            line[2:].strip()
            for line in user.splitlines()
            if line.startswith("- ")
        }
        m_counts = re.search(r"Target counts \([^)]*\):\s*(.+)", user)
        counts: list[tuple[str, int]] = []
        if m_counts:
            for part in m_counts.group(1).split(","):
                if ":" in part:
                    k, v = part.split(":", 1)
                    counts.append((k.strip(), max(1, int(v.strip()))))
        if not counts:
            counts = [("multiple_choice", 5)]

        is_vi = bool(re.search(r"Target language:\s*Vietnamese", user, re.IGNORECASE))
        heavy = "EXERCISE_HEAVY" in user
        mixed_ex = "MIXED_WITH_EXERCISES" in user
        light_ex = "LIGHT_EXERCISE" in user
        ex_sources = [s for s in sources if 'kind="exercise"' in s[2]]
        th_sources = [s for s in sources if 'kind="exercise"' not in s[2]]
        questions = []
        seq = 0
        for qtype, qty in counts:
            for i in range(qty):
                seq += 1
                pick_ex = bool(ex_sources) and (
                    heavy
                    or (mixed_ex and (not th_sources or seq % 10 < 7))
                    or (light_ex and (not th_sources or seq % 10 < 5))
                )
                pool = ex_sources if pick_ex else (th_sources or sources)
                aid_str, title, _, body = pool[(seq - 1) % len(pool)]
                aid = int(aid_str)
                lines = [ln.strip() for ln in body.splitlines() if len(ln.strip()) >= 6]
                snippet = lines[i % len(lines)] if lines else title
                tag = f"[v{seq}-{i}]"
                while True:
                    cand_text = (
                        {
                            "multiple_choice": (
                                f"Phương án nào giải thích đúng về {title[:40]} {tag}?"
                            ),
                            "true_false": (
                                f"Đánh giá các mệnh đề sau về {title[:40]} {tag}:"
                                if i % 2 == 1
                                else f"Nhận định về {title[:40]} {tag}: {snippet[:80]} là đúng."
                            ),
                            "short_answer": (
                                f"Giải thích ngắn gọn cơ chế chính của {title[:40]} {tag}."
                            ),
                            "essay": (
                                f"Phân tích và so sánh nguyên lý cốt lõi của {title[:40]} {tag}."
                            ),
                        }[qtype]
                        if is_vi
                        else {
                            "multiple_choice": (
                                f"Which option accurately explains {title[:40]} {tag}?"
                            ),
                            "true_false": (
                                f"Evaluate the following statements about {title[:40]} {tag}:"
                                if i % 2 == 1
                                else f"{title[:40]} {tag}: {snippet[:90]} is conceptually accurate."
                            ),
                            "short_answer": (
                                f"Briefly explain the key mechanism of {title[:40]} {tag}."
                            ),
                            "essay": (
                                f"Analyze and compare the core principles of {title[:40]} {tag}."
                            ),
                        }[qtype]
                    )
                    if cand_text[:140] not in asked:
                        break
                    seq += 1
                    tag = f"[v{seq}-{i}]"

                if qtype == "multiple_choice":
                    ans = (
                        f"Nguyên lý chính {seq} của {title[:25]}"
                        if is_vi
                        else f"Key principle {seq} from {title[:25]}"
                    )
                    questions.append(
                        {
                            "type": "multiple_choice",
                            "text": cand_text,
                            "options": (
                                [
                                    ans,
                                    f"Nhận định sai A ({seq})",
                                    f"Nhận định sai B ({seq})",
                                    f"Nhận định sai C ({seq})",
                                ]
                                if is_vi
                                else [
                                    ans,
                                    f"Incorrect claim A ({seq})",
                                    f"Incorrect claim B ({seq})",
                                    f"Incorrect claim C ({seq})",
                                ]
                            ),
                            "correct_answer": ans,
                            "explanation": (
                                f"Đúng: {ans} khớp với {title}. Các phương án khác sai vì "
                                f"trái ngược đoạn {snippet[:70]}."
                                if is_vi
                                else f"Correct: {ans} matches {title}. Distractors invert or "
                                f"contradict {snippet[:70]}."
                            ),
                            "topic": title[:120],
                            "asset_id": aid,
                            "rubric": [],
                        }
                    )
                elif qtype == "true_false":
                    if i % 2 == 1:
                        questions.append(
                            {
                                "type": "true_false",
                                "text": cand_text,
                                "options": (
                                    [
                                        f"Mệnh đề a ({seq}): nội dung {snippet[:40]} là chính xác.",
                                        f"Mệnh đề b ({seq}): đảo ngược ý trong {title[:25]}.",
                                        f"Mệnh đề c ({seq}): tính chất suy ra từ {title[:25]}.",
                                        f"Mệnh đề d ({seq}): trường hợp ngoại lệ không đúng.",
                                    ]
                                    if is_vi
                                    else [
                                        f"Statement a ({seq}): {snippet[:45]}",
                                        f"Statement b ({seq}): Inverted rule in {title[:25]}",
                                        f"Statement c ({seq}): Derived property of {title[:25]}",
                                        f"Statement d ({seq}): Unrelated edge case",
                                    ]
                                ),
                                "correct_answer": "true|false|true|false",
                                "explanation": (
                                    f"a) Đúng theo {title[:30]}; b) Sai vì đảo điều kiện; "
                                    "c) Đúng theo hệ quả; d) Sai vì ngoại lệ."
                                    if is_vi
                                    else f"a) True per {title[:30]}; b) False (inverted rule); "
                                    "c) True consequence; d) False edge case."
                                ),
                                "topic": title[:120],
                                "asset_id": aid,
                                "rubric": [],
                            }
                        )
                    else:
                        questions.append(
                            {
                                "type": "true_false",
                                "text": cand_text,
                                "options": ["true", "false"],
                                "correct_answer": "true",
                                "explanation": (
                                    f"a) Đúng theo {title[:30]}; b) Sai vì đảo điều kiện; "
                                    "c) Đúng theo hệ quả; d) Sai vì ngoại lệ."
                                    if is_vi
                                    else f"a) True per {title[:30]}; b) False (inverted rule); "
                                    "c) True consequence; d) False edge case."
                                ),
                                "topic": title[:120],
                                "asset_id": aid,
                                "rubric": [],
                            }
                        )
                elif qtype == "short_answer":
                    questions.append(
                        {
                            "type": "short_answer",
                            "text": cand_text,
                            "options": [],
                            "correct_answer": (
                                f"Giải thích trọng tâm từ {title[:30]}: {snippet[:100]}"
                                if is_vi
                                else f"{snippet[:120]} ({title[:30]})"
                            ),
                            "explanation": (
                                f"Dựa vào phần {title}: {snippet[:120]}"
                                if is_vi
                                else f"Grounded in {title}: {snippet[:120]}"
                            ),
                            "topic": title[:120],
                            "asset_id": aid,
                            "rubric": [],
                        }
                    )
                else:
                    questions.append(
                        {
                            "type": "essay",
                            "text": cand_text,
                            "options": [],
                            "correct_answer": (
                                f"Phân tích có cấu trúc về {title[:40]}: {snippet[:130]}"
                                if is_vi
                                else f"Structured analysis of {title[:40]}: {snippet[:150]}"
                            ),
                            "explanation": (
                                f"Phân tích toàn diện dựa trên {title}."
                                if is_vi
                                else f"Comprehensive analysis grounded in {title}."
                            ),
                            "topic": title[:120],
                            "asset_id": aid,
                            "rubric": (
                                [
                                    {"name": "Ý chính xác", "weight": 50},
                                    {"name": "Lập luận và ví dụ", "weight": 30},
                                    {"name": "Trình bày rõ ràng", "weight": 20},
                                ]
                                if is_vi
                                else [
                                    {"name": "Core concepts", "weight": 50},
                                    {"name": "Reasoning & steps", "weight": 30},
                                    {"name": "Clarity", "weight": 20},
                                ]
                            ),
                        }
                    )
        return schema.model_validate({"questions": questions[:25]})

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

    def _stub_book_supplement(self, user: str, schema):
        """Deterministic offline supplement cards from existing cards / prompt."""
        instr_match = re.search(r"Student supplement instruction:\s*(.+)", user)
        instr = instr_match.group(1).strip() if instr_match else ""
        if instr.startswith("(none"):
            instr = ""
        is_vi = ("Preferred language: vi" in user) or any(
            ch in instr.lower() for ch in ("ă", "â", "đ", "ê", "ô", "ơ", "ư", "bổ sung", "bài tập")
        )
        low = instr.lower()
        if "flashcard" in low or "thẻ ghi nhớ" in low:
            front_txt = (
                "Khái niệm trọng tâm cần nhớ" if is_vi else "Key concept to recall"
            )
            back_txt = instr or (
                "Tóm tắt ý chính từ tài liệu." if is_vi else "Concise takeaway from notes."
            )
            cards = [
                {
                    "title": "Thẻ ghi nhớ bổ sung" if is_vi else "Supplementary Flashcards",
                    "format": "flashcard",
                    "cards": [
                        {
                            "front": front_txt,
                            "back": back_txt,
                        }
                    ],
                }
            ]
        elif "quiz" in low or "trắc nghiệm" in low or "câu hỏi" in low:
            topic_txt = instr or ("chủ đề chính" if is_vi else "core topic")
            q_txt = (
                f"Câu hỏi vận dụng ({topic_txt}): Nêu điều kiện áp dụng."
                if is_vi
                else f"Practice check ({topic_txt}): State the key condition."
            )
            ans_txt = (
                "Áp dụng theo định nghĩa và điều kiện biên."
                if is_vi
                else "Apply the core definition and boundary condition."
            )
            cards = [
                {
                    "title": "Câu hỏi ôn tập bổ sung" if is_vi else "Supplementary Review Quiz",
                    "format": "quiz",
                    "items": [{"question": q_txt, "answer": ans_txt}],
                }
            ]
        else:
            default_head = (
                "Kiến thức & ví dụ bổ sung" if is_vi else "Supplementary Concepts & Practice"
            )
            heading = instr[:70] if instr else default_head
            point_vi = instr or "Tổng hợp ý còn thiếu, công thức và lưu ý thường gặp."
            point_en = instr or "Complementary summary, formulas, and exam pitfalls."
            md = (
                f"## {heading}\n\n"
                f"- **Điểm bổ sung:** {point_vi}\n"
                "- **Ví dụ minh họa:** Trình bày từng bước giải mẫu để dễ đối chiếu."
                if is_vi
                else f"## {heading}\n\n"
                f"- **Key addition:** {point_en}\n"
                "- **Worked example:** Step-by-step walkthrough complementing existing cards."
            )
            cards = [
                {
                    "title": f"Bổ sung: {heading}" if is_vi else f"Supplement: {heading}",
                    "format": "text",
                    "markdown": md,
                }
            ]
        return schema.model_validate({"cards": cards})
