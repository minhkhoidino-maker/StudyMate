"""Exams from Books (v2 WP08): questions by rules (A07), exam level and stars (A09), AI only as a
checked polish, and mistakes saved back into a Book."""

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db import engine
from src.exams import difficulty, templates
from src.exams.generator import Terms, candidates, choose, definitions, whole_term
from src.exams.grading import normalize
from src.models.schemas import QuestionType
from src.models.tables import MasteryStateRow, QuestionRow, UserRow

API = "/api/v1"
MC, TF = QuestionType.multiple_choice, QuestionType.true_false
FILL, SHORT, ESSAY = QuestionType.fill_blank, QuestionType.short_answer, QuestionType.essay
ALL = [MC, TF, FILL, SHORT, ESSAY]

VI = """# Chương 2: Cấu trúc dữ liệu

**Ngăn xếp** là cấu trúc dữ liệu hoạt động theo nguyên tắc vào sau ra trước.
Hàng đợi là cấu trúc dữ liệu hoạt động theo nguyên tắc vào trước ra trước.
Danh sách liên kết là cấu trúc gồm các nút nối với nhau bằng con trỏ.
Cây nhị phân là cây mà mỗi nút có nhiều nhất hai nút con.
Bảng băm là cấu trúc ánh xạ khóa tới giá trị bằng một hàm tính chỉ số.
Hàm tự gọi lại chính nó được gọi là đệ quy.

Trình duyệt dùng ngăn xếp để lưu các trang đã mở và quay lại trang trước.
Máy in dùng hàng đợi để in các tài liệu theo đúng thứ tự gửi đến.
Khi duyệt cây nhị phân, ta thường dùng đệ quy hoặc một ngăn xếp phụ.
Danh sách liên kết cho phép chèn phần tử nhanh nhưng truy cập ngẫu nhiên chậm.
"""


def asset(
    number: int, content: dict, title: str = "Cấu trúc dữ liệu", **measure
) -> SimpleNamespace:
    return SimpleNamespace(
        id=number, book_id=1, title=title, content=content, measure=measure or {"difficulty": 0.5}
    )


def text_asset(number: int = 1, text: str = VI, **measure) -> SimpleNamespace:
    return asset(number, {"format": "text", "markdown": text}, **measure)


# --- A07 ----------------------------------------------------------------------------------------


def test_definitions_in_both_languages() -> None:
    found = {term: meaning for term, meaning, _ in definitions(VI)}
    assert found["Ngăn xếp"].startswith("cấu trúc dữ liệu") and "đệ quy" in found
    english = "A stack is a list where the last item added is removed first. It is very fast today."
    assert [term for term, *_ in definitions(english)] == ["stack"]
    assert definitions("Đây là một ví dụ rất hay về cấu trúc dữ liệu.") == []


def test_every_type_comes_out_checked() -> None:
    drafts = candidates([text_asset()], 10, ALL)
    assert {draft.type for draft in drafts} == set(ALL)
    for draft in drafts:
        if draft.type == MC:
            assert len({normalize(option) for option in draft.options}) == 4
            assert draft.correct_answer in draft.options
        if draft.type == FILL:
            assert draft.text.count("___") == 1
            assert normalize(draft.correct_answer) not in normalize(draft.text)
        assert "Chương 2" not in draft.text  # never from a heading
        assert 0 <= draft.confidence <= 1 and draft.asset_id == 1


def test_false_statements_are_marked_false() -> None:
    drafts = [d for d in candidates([text_asset()], 10, [TF]) if d.correct_answer == "false"]
    assert drafts and all(d.text not in VI.replace("**", "") for d in drafts)


def test_own_cards_and_quiz_items_keep_the_students_answer() -> None:
    cards = [{"front": f"Từ {n}", "back": f"Nghĩa đầy đủ của từ số {n} nhé"} for n in range(5)]
    quiz = [
        {"question": "Thủ đô của Pháp?\nA. Rome\nB. Paris\nC. Berlin\nD. Madrid", "answer": "B"},
        {"question": "TCP là giao thức tin cậy.", "answer": "Đúng"},
        {"question": "Câu chưa có đáp án", "answer": ""},
    ]
    assets = [
        asset(1, {"format": "flashcard", "cards": cards}, title="Từ vựng"),
        asset(2, {"format": "quiz", "items": quiz}, title="Ôn tập"),
    ]
    drafts = candidates(assets, 10, [MC, TF, SHORT])
    short = {d.text: d.correct_answer for d in drafts if d.type == SHORT}
    assert short["Từ 1 là gì?"] == cards[1]["back"]
    own = [d for d in drafts if d.asset_id == 2]
    assert [(d.type, d.correct_answer) for d in own] == [(MC, "Paris"), (TF, "true")]
    assert own[0].text == "Thủ đô của Pháp?" and all(d.confidence == 1 for d in own)


def test_comparison_panels_ask_which_one() -> None:
    panels = [
        {"title": "TCP", "details": ["có bắt tay ba bước", "là giao thức tầng giao vận"]},
        {"title": "UDP", "details": ["không bảo đảm thứ tự gói", "là giao thức tầng giao vận"]},
    ]
    drafts = candidates([asset(1, {"format": "comparison", "panels": panels})], 5, [FILL])
    assert {(d.text, d.correct_answer) for d in drafts} == {
        ("___: có bắt tay ba bước", "TCP"),
        ("___: không bảo đảm thứ tự gói", "UDP"),
    }  # what both share is not asked


def test_wrong_options_are_met_near_the_answer() -> None:
    sentences = ["Ngăn xếp và hàng đợi", "Hàng đợi và ngăn xếp", "Mặt trời", "Biển xanh", "Núi cao"]
    terms = Terms(["Ngăn xếp", "Hàng đợi", "Mặt trời", "Biển xanh", "Số 12"], sentences)
    assert terms.wrong_options("Ngăn xếp", "Ngăn xếp là gì")[0] == "hàng đợi"
    assert "Số 12" not in terms.wrong_options("Ngăn xếp", "Ngăn xếp là gì", 9)
    assert "hàng đợi" not in terms.wrong_options("Ngăn xếp", "Ngăn xếp khác hàng đợi", 9)


def test_terms_are_whole_and_never_from_a_formula() -> None:
    text = "Tăng hiệu điện thế thì dòng điện tăng. Giảm hiệu điện thế thì dòng điện giảm."
    assert whole_term("hiệu điện", text) == "hiệu điện thế"
    assert whole_term("dòng điện", text) == "dòng điện"
    assert whole_term("ánh sáng", "Cây cần ánh sáng để lớn, dùng ánh sáng để sống.") == "ánh sáng"
    said = "The top number tells how many parts. The low number tells how many parts."
    assert whole_term("number tells", said) is None
    maths = "Tích vô hướng $\\langle x, y \\rangle$ dùng $\\langle$ và $\\rangle$ để viết gọn lại."
    drafts = candidates([text_asset(text=f"{maths}\n{maths} Tích vô hướng rất hay.")], 5, [FILL])
    assert all("angle" not in draft.correct_answer for draft in drafts)


def test_weak_assets_get_more_questions_and_ideas_do_not_repeat() -> None:
    other = VI.replace("Ngăn xếp", "Chồng đĩa").replace("ngăn xếp", "chồng đĩa")
    assets = [text_asset(1), text_asset(2, other)]
    drafts = candidates(assets, 9, [FILL])
    words = {1: 150, 2: 150}
    plain = choose(drafts, 6, [FILL], words=words)
    boosted = choose(drafts, 6, [FILL], words=words, weak={2})
    count = [sum(d.asset_id == 2 for d in picked) for picked in (plain, boosted)]
    assert count[0] == 3 and count[1] == 4
    ideas = [(d.asset_id, d.explanation) for d in boosted]
    assert len(set(ideas)) == len(ideas)


def test_calculation_templates_are_right() -> None:
    import random

    text = "Hệ nhị phân và cách đổi số. Đạo hàm của hàm số. Trung bình cộng."
    for seed in range(30):
        made = templates.questions(text, [FILL, MC], random.Random(seed))
        assert len(made) >= 6
        for question in made:
            said, answer = question["text"], question["correct_answer"]
            if "thập phân) sang hệ nhị phân" in said:
                assert int(answer, 2) == int(said.split()[2])
            if "Số nhị phân" in said:
                assert int(said.split()[3], 2) == int(answer)
            assert question["type"] != MC or len(set(question["options"])) == 4
    assert templates.questions("Lịch sử Việt Nam", [FILL], random.Random(1)) == []


# --- A09 ----------------------------------------------------------------------------------------


def test_harder_questions_never_lower_the_level() -> None:
    base = [0.3] * 10
    for extra in (0.3, 0.5, 0.9):
        assert difficulty.exam_difficulty([*base, extra], False) >= difficulty.exam_difficulty(
            base, False
        )
    assert difficulty.exam_difficulty(base, True) > difficulty.exam_difficulty(base, False)
    assert [difficulty.level_of(v) for v in (0, 0.2, 0.5, 0.79, 1)] == [1, 2, 3, 4, 5]


def test_question_difficulty_prefers_real_answers() -> None:
    assert difficulty.question_difficulty(0.4, [1.0] * 9) == (0.4, False)
    assert difficulty.question_difficulty(0.4, [1.0] * 9 + [0.0]) == (pytest.approx(0.1), True)
    assert difficulty.estimate(0.5, ESSAY) > difficulty.estimate(0.5, MC)
    assert difficulty.from_elo(difficulty.to_elo(0.3)) == pytest.approx(0.3)
    assert difficulty.starting_elo(0.5, [1.0] * 10) == pytest.approx(0.5)


# --- In the app -----------------------------------------------------------------------------------


def make_book(client: TestClient, text: str = VI, name: str = "CTDL") -> tuple[int, int]:
    book_id = client.post(f"{API}/books", json={"name": name}).json()["id"]
    content = {"format": "text", "markdown": text}
    res = client.post(
        f"{API}/books/{book_id}/assets", json={"title": "Chương 2", "content": content}
    )
    assert res.status_code == 201, res.text
    return book_id, res.json()["id"]


def make_exam(client: TestClient, status: int = 201, **body) -> dict:
    settings = {"num_questions": 5, "types": ["multiple_choice", "true_false"]} | body.pop(
        "settings", {}
    )
    res = client.post(f"{API}/exams", json={"title": "Ôn chương 2", "settings": settings, **body})
    assert res.status_code == status, res.text
    return res.json()


def take(client: TestClient, exam: dict, right: bool) -> dict:
    attempt = client.post(f"{API}/exams/{exam['id']}/attempts", json={"mode": "practice"}).json()
    with Session(engine) as db:
        rows = db.scalars(select(QuestionRow).where(QuestionRow.exam_id == exam["id"])).all()
        key = {row.id: row.correct_answer for row in rows}
    for question_id, answer in key.items():
        body = {"question_id": question_id, "answer": answer if right else "sai bét"}
        client.put(f"{API}/attempts/{attempt['id']}/answers", json=body)
    return client.post(f"{API}/attempts/{attempt['id']}/submit").json()["attempt"]


def test_an_exam_from_a_book_uses_ai_with_ratios_and_order(signed_in: TestClient) -> None:
    book_id, asset_id = make_book(signed_in)
    # fill_blank is rejected in exams
    make_exam(
        signed_in,
        422,
        source_book_ids=[book_id],
        settings={"num_questions": 5, "types": ["fill_blank"]},
    )

    exam = make_exam(
        signed_in,
        source_book_ids=[book_id],
        settings={
            "num_questions": 10,
            "types": ["essay", "multiple_choice", "short_answer", "true_false"],
        },
    )
    assert exam["source_book_ids"] == [book_id] and exam["question_count"] == 10
    assert 1 <= exam["level"] <= 5 and exam["star_value"] > 0 and exam["course_id"] is not None
    with Session(engine) as db:
        rows = db.scalars(
            select(QuestionRow)
            .where(QuestionRow.exam_id == exam["id"])
            .order_by(QuestionRow.position)
        ).all()
        assert {row.asset_id for row in rows} == {asset_id}
        assert all(row.difficulty_elo is not None and row.gen_confidence for row in rows)
        types = [row.type for row in rows]
        assert QuestionType.fill_blank.value not in types
        # Realistic weights give more MC than Essay; essays/short-answer appear at the end
        assert types.count(QuestionType.multiple_choice.value) >= types.count(
            QuestionType.essay.value
        )
        order = {"multiple_choice": 0, "true_false": 1, "short_answer": 2, "essay": 3}
        assert [order[t] for t in types] == sorted(order[t] for t in types)
        essay_rows = [r for r in rows if r.type == QuestionType.essay.value]
        assert essay_rows and sum(c["weight"] for c in essay_rows[0].rubric) == 100
    att = signed_in.post(f"{API}/exams/{exam['id']}/attempts", json={"mode": "practice"}).json()
    asked = signed_in.get(f"{API}/attempts/{att['id']}/questions").json()
    essay_public = [q for q in asked if q["type"] == "essay"]
    assert essay_public and sum(c["weight"] for c in essay_public[0]["rubric"]) == 100
    assert "correct_answer" not in essay_public[0] and "explanation" not in essay_public[0]
    take(signed_in, exam, right=False)
    with Session(engine) as db:
        assert db.scalars(select(MasteryStateRow)).one().weak is True


def test_exam_returns_ai_unavailable_when_ai_is_disabled(signed_in: TestClient) -> None:
    book_id, _ = make_book(signed_in)
    with Session(engine) as db:
        user = db.scalars(select(UserRow)).one()
        user.ai_enabled = False
        db.commit()
    err = make_exam(signed_in, 503, source_book_ids=[book_id])["error"]
    assert err["code"] == "AI_UNAVAILABLE"


def test_a_whole_course_selected_assets_and_a_topic(signed_in: TestClient) -> None:
    book_id, asset_id = make_book(signed_in)
    course_id = signed_in.get(f"{API}/books/{book_id}").json()["course_id"]
    assert make_exam(signed_in, course_id=course_id, whole_course=True)["question_count"] == 5
    assert make_exam(signed_in, source_asset_ids=[asset_id])["source_asset_ids"] == [asset_id]
    make_exam(signed_in, 422, source_asset_ids=[asset_id], topic="quang hợp")
    make_exam(signed_in, 422)  # no source at all
    make_exam(signed_in, 404, source_book_ids=[999])


def test_contradicting_choices_are_blocked(signed_in: TestClient) -> None:
    book_id, _ = make_book(signed_in)
    settings = {"difficulty": "easy", "target_level": 5}
    error = make_exam(signed_in, 422, source_book_ids=[book_id], settings=settings)["error"]
    assert error["details"]["allowed_levels"] == [1, 3]


def test_too_little_content_says_so(signed_in: TestClient) -> None:
    book_id, _ = make_book(signed_in, "Ngắn quá.")
    error = make_exam(signed_in, 422, source_book_ids=[book_id])["error"]
    assert error["code"] == "NOT_ENOUGH_CONTENT"


def test_a_personal_exam_asks_old_mistakes_again(signed_in: TestClient) -> None:
    book_id, _ = make_book(signed_in)
    first = make_exam(signed_in, source_book_ids=[book_id])
    take(signed_in, first, right=False)

    def texts(exam: dict) -> set[str]:
        with Session(engine) as db:
            query = select(QuestionRow.text).where(QuestionRow.exam_id == exam["id"])
            return set(db.scalars(query))

    second = make_exam(signed_in, source_book_ids=[book_id], settings={"num_questions": 7})
    assert len(texts(second)) == second["question_count"]
    assert len(texts(first) & texts(second)) >= 2


def test_felt_level_needs_a_finished_exam(signed_in: TestClient) -> None:
    book_id, _ = make_book(signed_in)
    exam = make_exam(signed_in, source_book_ids=[book_id])
    url = f"{API}/exams/{exam['id']}/felt-level"
    assert signed_in.put(url, json={"felt_level": 5}).status_code == 409
    take(signed_in, exam, right=True)
    rated = signed_in.put(url, json={"felt_level": 5}).json()
    assert rated["felt_level"] == 5 and rated["level"] >= exam["level"]


def test_mistakes_become_a_quiz_or_cards(signed_in: TestClient) -> None:
    book_id, _ = make_book(signed_in)
    exam = make_exam(signed_in, source_book_ids=[book_id])
    attempt = take(signed_in, exam, right=False)
    url = f"{API}/attempts/{attempt['id']}/mistakes"
    quiz = signed_in.post(url, json={"format": "quiz"})
    assert quiz.status_code == 201, quiz.text
    assert quiz.json()["book_id"] == book_id and len(quiz.json()["content"]["items"]) == 5
    cards = signed_in.post(url, json={"format": "flashcard"}).json()
    assert cards["format"] == "flashcard" and cards["created_by"] == "exam"
    clean = take(signed_in, make_exam(signed_in, source_book_ids=[book_id]), right=True)
    assert signed_in.post(f"{API}/attempts/{clean['id']}/mistakes", json={}).status_code == 409


def test_multi_statement_true_false_in_exam_and_cards(signed_in: TestClient) -> None:
    book_id, _ = make_book(signed_in)
    exam = make_exam(
        signed_in,
        source_book_ids=[book_id],
        settings={"num_questions": 5, "types": ["true_false"]},
    )
    with Session(engine) as db:
        rows = db.scalars(select(QuestionRow).where(QuestionRow.exam_id == exam["id"])).all()
        multi = [r for r in rows if len(r.options or []) >= 2 and r.options != ["true", "false"]]
        assert multi, "Stub exam batch should include multi-statement True/False questions"
        q = multi[0]
        assert len(q.correct_answer.split("|")) == len(q.options)

    attempt = signed_in.post(f"{API}/exams/{exam['id']}/attempts", json={"mode": "practice"}).json()
    # Submit a partial answer (flip first statement of multi-statement question)
    parts = q.correct_answer.split("|")
    partial = ["false" if parts[0] == "true" else "true", *parts[1:]]
    signed_in.put(
        f"{API}/attempts/{attempt['id']}/answers",
        json={"question_id": q.id, "answer": "|".join(partial)},
    )
    res = signed_in.post(f"{API}/attempts/{attempt['id']}/submit").json()
    graded = next(a for a in res["attempt"]["answers"] if a["question_id"] == q.id)
    assert graded["credit"] == pytest.approx(0.75)

    cards = signed_in.post(
        f"{API}/attempts/{attempt['id']}/mistakes", json={"format": "flashcard"}
    )
    assert cards.status_code == 201, cards.text
    card_texts = "\n".join(
        c["front"] + " -> " + c["back"] for c in cards.json()["content"]["cards"]
    )
    assert "a)" in card_texts and "b)" in card_texts


def test_source_why_and_new_question_work_without_a_file(signed_in: TestClient) -> None:
    book_id, asset_id = make_book(signed_in)
    exam = make_exam(signed_in, source_book_ids=[book_id])
    take(signed_in, exam, right=False)
    question = signed_in.get(f"{API}/exams/{exam['id']}/questions").json()[0]
    source = signed_in.get(f"{API}/questions/{question['id']}/source").json()
    assert source["asset_id"] == asset_id and source["snippet"]
    why = signed_in.post(f"{API}/questions/{question['id']}/why", json={"answer": "x"})
    assert why.status_code == 200 and why.json()["sentence"]
    new = signed_in.post(f"{API}/questions/{question['id']}/regenerate").json()
    assert new["text"] != question["text"] and new["status"] == "unverified"


def test_other_students_books_are_not_found(signed_in: TestClient) -> None:
    book_id, asset_id = make_book(signed_in)
    other = TestClient(signed_in.app)
    body = {"name": "Bo", "email": "bo@example.com", "password": "secret123",
            "confirm_password": "secret123"}  # fmt: skip
    assert other.post(f"{API}/auth/signup", json=body).status_code == 201
    make_exam(other, 404, source_book_ids=[book_id])
    make_exam(other, 404, source_asset_ids=[asset_id])


def test_exam_keeps_single_language_throughout(signed_in: TestClient, monkeypatch) -> None:
    from src.exams import checks, from_books
    from src.models.schemas import ExamAiBatch, ExamAiDraft

    en_with_vi_heading = (
        "Stacks push and pop elements in last-in first-out order with constant time complexity "
        "for insert and remove operations. Chương 1."
    )
    assert checks.dominant_language([en_with_vi_heading]) == "en"
    assert checks.dominant_language([VI]) == "vi"

    book_id, asset_id = make_book(signed_in)  # Vietnamese content even if UI lang is en
    seen_headers: list[str] = []

    class _MixedLLM:
        def generate_json(self, system, user_prompt, schema):
            seen_headers.append(user_prompt.splitlines()[:5])
            questions = [
                ExamAiDraft(
                    type="multiple_choice",
                    text="Leaked English question about stack operations?",
                    options=["Top", "Bottom", "Middle", "None"],
                    correct_answer="Top",
                    explanation="Top of the stack is accessed first.",
                    topic="Stack",
                    asset_id=asset_id,
                ),
            ]
            for i in range(6):
                ans = f"Ngăn xếp xử lý theo LIFO ({i})"
                questions.append(
                    ExamAiDraft(
                        type="multiple_choice",
                        text=f"Cấu trúc dữ liệu ngăn xếp hoạt động như thế nào ({i})?",
                        options=[
                            ans,
                            f"Theo nguyên tắc FIFO ({i})",
                            f"Truy cập ngẫu nhiên chỉ số ({i})",
                            f"Sắp xếp tự động ({i})",
                        ],
                        correct_answer=ans,
                        explanation="Ngăn xếp lấy phần tử vào sau ra trước.",
                        topic="Ngăn xếp",
                        asset_id=asset_id,
                    )
                )
            return ExamAiBatch(questions=questions)

    monkeypatch.setattr(from_books, "_llm", lambda db, user: _MixedLLM())
    exam = make_exam(
        signed_in,
        source_book_ids=[book_id],
        settings={"num_questions": 5, "types": ["multiple_choice"]},
    )
    assert any("Target language: Vietnamese" in ln for hdr in seen_headers for ln in hdr)
    with Session(engine) as db:
        rows = db.scalars(select(QuestionRow).where(QuestionRow.exam_id == exam["id"])).all()
        assert len(rows) == 5
        assert all("Leaked English" not in r.text for r in rows)
        assert all(
            checks.question_matches_language(r.text, r.options, r.explanation, "vi") for r in rows
        )


def test_exercise_signal_avoids_false_positives_and_weights_volume() -> None:
    from src.exams import checks

    currency = "Chi phí $10 và giảm còn $5. Tổng hóa đơn là $1,250.50 mỗi tháng."
    url_abbr = (
        "Xem https://example.com/watch?v=abc&t=120&list=xyz để học.\n"
        "CPU = Central Processing Unit\n"
        "GDP = Gross Domestic Product\n"
        "RAM = Random Access Memory\n"
    )
    prose_title_list = (
        "1. Khái niệm cơ bản trong triết học.\n"
        "2. Đặc điểm và vai trò trong đời sống.\n"
        "3. Áp dụng thực tiễn qua ví dụ minh họa để tìm hiểu bản chất.\n"
        "```\nfor example this is plain text\nreturn to earlier section\n```\n"
    )
    assert checks.exercise_signal(currency, "Kinh tế vi mô") < checks.EXERCISE_THRESHOLD
    assert checks.exercise_signal(url_abbr, "Từ viết tắt") < checks.EXERCISE_THRESHOLD
    assert (
        checks.exercise_signal(prose_title_list, "Bài 1: Khái niệm cơ bản", "quiz")
        < checks.EXERCISE_THRESHOLD
    )

    # Volume weighting: 2 short formula notes alongside a 2000-char lecture stay light, never heavy
    mode, _ = checks.exercise_profile([(2000, 0.0), (150, 0.8), (150, 0.8)])
    assert mode == "none"  # 300 / 2300 = 0.13 < 0.15
    mode_light, _ = checks.exercise_profile([(600, 0.0), (200, 0.8), (200, 0.8)])
    assert mode_light == "light_exercise"

    # smart_excerpt retains intro context plus exercise blocks located at the end of a long lesson
    long_doc = (
        "# Chương 3: Mở đầu\n\nKhái niệm nền tảng cần nhớ trước khi giải bài.\n\n"
        + "\n\n".join(f"Đoạn lý thuyết mở rộng thứ {i} giải thích thêm." for i in range(40))
        + "\n\n## Bài tập cuối chương\n\n"
        + "Bài tập 1: Tính $I = \\int_0^2 (3x^2 + 1)\\,dx = 10$ và giải $x^2 - 5x + 6 = 0$."
    )
    excerpt = checks.smart_excerpt(long_doc, 900)
    assert "Khái niệm nền tảng" in excerpt and "\\int_0^2" in excerpt


def test_exam_prioritizes_exercise_and_formula_materials(signed_in: TestClient) -> None:
    from src.exams import checks

    pure_theory = checks.exercise_signal(VI, "Chương 2: Lý thuyết")
    math_ex = "\n".join(
        [
            "# Bài tập Tích phân & Đạo hàm",
            "Bài tập 1: Tính $I = \\int_0^1 x^2 \\, dx = \\frac{1}{3}$ và giải $x^2 - 5x + 6 = 0$.",
            "Bài tập 2: Chứng minh $e^x \\ge 1 + x$ bằng đạo hàm $f'(x) = e^x - 1$.",
            "Bài tập 3: Tính giới hạn $\\lim_{x \\to 0} \\frac{\\sin x}{x} = 1$.",
            "Bài tập 4: Tính đạo hàm của hàm hợp $y = \\ln(x^2 + 1)$ tại điểm $x = 1$.",
            "Bài tập 5: Giải bất phương trình $\\log_2(x - 1) \\le 3$ và tìm tập nghiệm.",
            "Bài tập 6: Rút gọn biểu thức lượng giác $P = \\sin^2 x + \\cos^2 x + 2\\tan^2 x$.",
            "Bài tập 7: Tính tổng $S = \\sum_{k=1}^{n} k^2 = \\frac{n(n+1)(2n+1)}{6}$.",
            "Bài tập 8: Xác định cực trị hàm số $f(x) = x^3 - 3x + 2$ trên đoạn $[0, 2]$.",
        ]
    )
    assert pure_theory < checks.EXERCISE_THRESHOLD
    assert checks.exercise_signal(math_ex, "Bài tập") >= checks.EXERCISE_THRESHOLD

    book_id = signed_in.post(f"{API}/books", json={"name": "Giải tích 1"}).json()["id"]
    theory_res = signed_in.post(
        f"{API}/books/{book_id}/assets",
        json={"title": "Lý thuyết cấu trúc", "content": {"format": "text", "markdown": VI}},
    )
    ex_res = signed_in.post(
        f"{API}/books/{book_id}/assets",
        json={
            "title": "Bài tập công thức toán",
            "content": {"format": "text", "markdown": math_ex},
        },
    )
    assert theory_res.status_code == 201 and ex_res.status_code == 201
    ex_asset_id = ex_res.json()["id"]

    # Mixed book: keeps realistic type weights while skewing >=60% questions toward exercises
    exam = make_exam(
        signed_in,
        source_book_ids=[book_id],
        settings={
            "num_questions": 10,
            "types": ["multiple_choice", "true_false", "short_answer", "essay"],
        },
    )
    with Session(engine) as db:
        rows = db.scalars(select(QuestionRow).where(QuestionRow.exam_id == exam["id"])).all()
        assert len(rows) == 10
        ex_hits = sum(1 for r in rows if r.asset_id == ex_asset_id)
        assert ex_hits >= 5


def test_exam_from_lecture_and_lesson_filter(signed_in: TestClient) -> None:
    from src.exams.from_books import source_assets
    from src.models.schemas import ExamCreate
    from src.models.tables import BookRow, LectureLessonRow, LectureRow, LectureUnitRow

    book_id = signed_in.post(f"{API}/books", json={"name": "Lecture Source Book"}).json()["id"]
    a1 = signed_in.post(
        f"{API}/books/{book_id}/assets",
        json={"title": "Lesson 1 Asset", "content": {"format": "text", "markdown": VI}},
    ).json()["id"]
    a2 = signed_in.post(
        f"{API}/books/{book_id}/assets",
        json={"title": "Lesson 2 Asset", "content": {"format": "text", "markdown": VI}},
    ).json()["id"]

    with Session(engine) as db:
        user = db.scalars(select(UserRow)).first()
        book = db.get(BookRow, book_id)
        assert user is not None and book is not None
        lec = LectureRow(
            user_id=user.id, course_id=book.course_id, title="Bài giảng 1", book_ids=[book_id]
        )
        db.add(lec)
        db.flush()
        unit = LectureUnitRow(
            lecture_id=lec.id, position=0, title="Unit 1", summary="", asset_ids=[]
        )
        db.add(unit)
        db.flush()
        l1 = LectureLessonRow(
            lecture_id=lec.id,
            unit_id=unit.id,
            position=0,
            title="Bài 1",
            asset_ids=[a1],
            content_markdown=VI,
        )
        l2 = LectureLessonRow(
            lecture_id=lec.id,
            unit_id=unit.id,
            position=1,
            title="Bài 2",
            asset_ids=[a2],
            content_markdown=VI,
        )
        db.add_all([l1, l2])
        db.commit()
        lec_id, l2_id = lec.id, l2.id

        filtered = source_assets(
            db, user, ExamCreate(title="T", source_lecture_id=lec_id, source_lesson_ids=[l2_id])
        )
        assert [a.id for a in filtered] == [a2]

    exam = make_exam(signed_in, source_lecture_id=lec_id)
    assert exam["id"] > 0
    with Session(engine) as db:
        rows = db.scalars(select(QuestionRow).where(QuestionRow.exam_id == exam["id"])).all()
        assert len(rows) >= 5
