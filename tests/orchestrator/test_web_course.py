"""A course written from several web searches, with a Save card (CHT-16, schema v1.23; Khoa's
chat test B1/B2, 2026-11-29: one search on the whole sentence and "không thể soạn trọn một giáo
trình"; "môn này có mấy chương" was not tied to the subject)."""

import pytest

from src.ai.stub import StubClient
from src.core.config import get_settings
from src.models.schemas import WebSource
from src.orchestrator import course
from src.orchestrator.course import (
    chapter_count,
    course_queries,
    resolve_this_subject,
    slug,
    subject_of,
    wants_course,
)
from tests.orchestrator.test_teaching import _chat

ASK = (
    "Mình không biết gì về môn Kinh tế chính trị Mác - Lênin, hãy lên mạng soạn cho mình một "
    "giáo trình để học"
)
COURSE = "\n\n".join(
    f"## Chương {n}: Phần {n}\n- Ý chính {n} [W{n}]\nVí dụ: ví dụ {n}\nTự kiểm tra: câu {n}?"
    for n in range(1, 6)
)


@pytest.fixture
def web(monkeypatch: pytest.MonkeyPatch) -> list[str]:
    asked: list[str] = []

    def fake_search(query: str) -> list[WebSource]:
        asked.append(query)
        n = len(asked)
        shared = WebSource(title="Giáo trình chung", url="https://x.test/chung", snippet="s")
        own = WebSource(title=f"Nguồn {n}", url=f"https://x.test/{n}", snippet=f"đoạn {n}")
        return [shared, own]

    monkeypatch.setattr(course, "search_web", fake_search)
    monkeypatch.setattr(get_settings(), "TAVILY_API_KEY", "tvly-test")
    monkeypatch.setattr(
        StubClient,
        "_raw_text",
        lambda self, system, user, json_mode: COURSE if "Subject:" in user else "[stub]",
    )
    return asked


def test_the_subject_and_the_request_are_found() -> None:
    assert wants_course(ASK) and subject_of(ASK) == "Kinh tế chính trị Mác - Lênin"
    assert not wants_course("soạn đề cương ôn tập từ file này")
    assert subject_of("soạn cho mình tài liệu để học về lập trình hướng đối tượng") == (
        "lập trình hướng đối tượng"
    )
    assert slug("Kinh tế chính trị Mác - Lênin") == "kinh-te-chinh-tri-mac-lenin"
    history = [("user", ASK), ("assistant", "…")]
    assert resolve_this_subject("môn này có mấy chương", history).startswith("Kinh tế chính trị")
    assert len(course_queries("Triết học", "vi")) == 4


def test_a_course_is_searched_four_ways_and_offered_to_save(signed_in, web) -> None:
    body = _chat(signed_in, ASK)
    assert body["route"] == "web" and "web_course" in body["checks_passed"]
    assert len(web) == 4 and all("Kinh tế chính trị Mác - Lênin" in q for q in web)
    assert len(body["web_sources"]) == 5  # the page every search found is kept once
    card = body["action"]
    assert card["type"] == "course_save"
    payload = card["payload"]
    assert payload["folder"] == "Giáo trình tự soạn" and payload["chapters"] == 5
    assert payload["file_name"] == "giao-trinh-kinh-te-chinh-tri-mac-lenin.md"
    assert chapter_count(payload["markdown"]) == 5
    assert "## Nguồn" in payload["markdown"] and "https://x.test/chung" in payload["markdown"]


def test_nothing_is_stored_before_the_button(signed_in, web) -> None:
    before = signed_in.get("/api/v1/files").json()
    _chat(signed_in, ASK)
    assert signed_in.get("/api/v1/files").json() == before
