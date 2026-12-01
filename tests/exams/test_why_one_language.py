"""The "Why?" panel of a practice exam reads in one language (EXM-21, EXM-22, 2026-11-29): Claude
Haiku wrote "ghi each dòng của A thành cột", and the "Tài liệu ghi" line showed "cả các phần tử
củaA với c." (a PDF line break cut the sentence and the PDF glued the symbol A to "của")."""

from src.exams.checks import best_sentence, stray_english

PDF = (
    "2.3. Định nghĩa (Phép nhân một số và một ma trận)\n"
    "Cho ma trậnA∈M m×n(K ) và c∈ K. Tích củac và A, ký hiệu\n"
    "là c.A hoặc đơn giảncA, là ma trận nhận từA bằng cách nhân tất\n"
    "cả các phần tử củaA với c. Nghĩa là,\n"
    "Nhận xét\nCấp của ma trậncA là m× n."
)


def test_the_source_sentence_is_whole_and_readable() -> None:
    sentence = best_sentence(
        PDF, "Tích của số c với ma trận A được xác định như thế nào?", "Nhân tất cả các phần tử"
    )
    assert sentence.endswith("bằng cách nhân tất cả các phần tử của A với c.")
    assert "từ A" in sentence and "củaA" not in sentence


def test_headings_on_their_own_line_stay_apart() -> None:
    from src.exams.checks import _readable

    assert "\nCấp của ma trận" in _readable(PDF)  # a heading line is not glued to the next one
    joined = _readable("Ma trận chuyển vị của A, ký hiệu là\nAt (hay AT) là ma trận nhận từ A")
    assert joined == "Ma trận chuyển vị của A, ký hiệu là At (hay AT) là ma trận nhận từ A"


def test_english_glue_words_are_found_outside_quotes() -> None:
    assert stray_english("ma trận chuyển vị ghi each dòng của A thành cột") == ["each"]
    assert stray_english('chuyển vị (transpose of A) là "the matrix"') == []
    assert stray_english("Theo định nghĩa, nhân mọi phần tử với c.") == []


def test_a_mixed_explanation_is_written_again_and_not_served_from_the_cache(signed_in) -> None:
    from sqlalchemy import update

    from src.ai.stub import StubClient
    from src.db import SessionLocal
    from src.models.schemas import WhyText
    from src.models.tables import QuestionRow
    from tests.exams.helpers import API, make_exam, practise_all

    exam = make_exam(signed_in, types=("multiple_choice",))
    practise_all(signed_in, exam["id"])
    question = signed_in.get(f"{API}/exams/{exam['id']}/questions").json()[0]
    with SessionLocal() as db:  # a Vietnamese question, with a mixed text already cached
        db.execute(
            update(QuestionRow)
            .where(QuestionRow.id == question["id"])
            .values(
                text="Ma trận chuyển vị của A được tạo như thế nào?",
                why_cache={"": "Ghi each dòng của A thành cột."},
            )
        )
        db.commit()
    asked: list[str] = []

    def explain(_system: str, user: str) -> WhyText:
        asked.append(user)
        first = len(asked) == 1
        return WhyText(text="Ghi each dòng thành cột." if first else "Ghi mỗi dòng thành cột.")

    StubClient.register(WhyText, explain)
    why = signed_in.post(f"{API}/questions/{question['id']}/why", json={"answer": ""}).json()
    assert why["text"] == "Ghi mỗi dòng thành cột."
    assert asked[0].startswith("Reply in Vietnamese.") and "(each)" in asked[1]
