"""A01 measurement, A10 blend and A21 part 1 (v2 WP06): the pure rules, then what an asset gets
when it is made, edited, renamed, rated or copied, and the AI shadow check."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from src.ai.mode import no_ai
from src.ai.stub import StubClient
from src.books import assets, measuring
from src.books.blend import blend, learn_bias
from src.books.effort import effort_factor, is_gibberish, is_off_topic
from src.books.measure import (
    LENGTH_CUTS,
    difficulty_of,
    features,
    key_terms,
    level_of,
    measure,
    time_factor_of,
)
from src.db import engine, utcnow
from src.models.schemas import MeasureProposal
from src.models.tables import AssetRow, AssetVersionRow, RefereeLogRow, UserRow

API = "/api/v1"
EASY = "Con mèo ngồi trên ghế. Nó ngủ rất ngon. Trời hôm nay đẹp. Bé ra sân chơi. "
VI = (
    "Đệ quy là cách một hàm tự gọi lại chính nó. Mỗi lần gọi, hàm giải một bài toán nhỏ hơn. "
    "Trường hợp cơ sở giúp hàm dừng lại. Nếu thiếu trường hợp cơ sở, hàm gọi mãi không dừng. "
    "Ngăn xếp lưu từng lần gọi hàm cho đến khi có kết quả."
)
EN = (
    "Recursion is when a function calls itself. Each call solves a smaller problem. "
    "The base case makes the function stop. Without a base case, the function never stops. "
    "The stack keeps every function call until there is a result."
)
DENSE = (
    "Asymptotic computational complexity characterises algorithmic behaviour independently of "
    "implementation particularities, notwithstanding architectural considerations, whereas "
    "amortised analysis distributes occasional expensive operations across sequences of "
    "inexpensive operations, $T(n) = 2T(n/2) + O(n)$, yielding logarithmic recurrences."
)


def sized(content: dict, text: str | None = None, **more):
    asset = SimpleNamespace(title="", content=content)
    return measure(asset, assets.asset_text(asset) if text is None else text, **more)


def text_box(markdown: str, **more):
    return sized({"format": "text", "markdown": markdown}, **more)


# --- A01 ----------------------------------------------------------------------------------------


def test_empty_image_and_video_assets() -> None:
    empty = text_box("")
    assert empty.completion_minutes == 0 and empty.confidence == 0 and empty.length_level == 1
    image = sized({"format": "image", "ocr_text": ""})
    assert image.length_words == 50 and 0 < image.confidence < 0.1
    video = sized({"format": "video", "url": "https://example.com/v", "duration_s": 600})
    assert video.completion_minutes == pytest.approx(15)  # 10 min × 1.5
    unknown = sized({"format": "video", "url": "https://example.com/v"})
    assert unknown.confidence < video.confidence


def test_adding_text_never_lowers_the_length() -> None:
    sizes = [text_box(VI * n).length_words for n in range(1, 8)]
    assert sizes == sorted(sizes) and sizes[0] > 0
    assert text_box(VI * 200).completion_minutes > 30


def test_formulas_code_and_tables_count_more_than_words() -> None:
    assert text_box("$a^2+b^2$").length_words == 15
    assert text_box("```python\nx = 1\n\ny = 2\n```").length_words == 20  # 2 lines of code
    assert text_box("| a | b |\n|---|---|\n| c | d |").length_words == 12


def test_practice_time_of_quizzes_and_cards() -> None:
    quiz = sized({"format": "quiz", "items": [{"question": "a?", "answer": "b"}] * 10})
    cards = sized({"format": "flashcard", "cards": [{"front": "a", "back": "b"}] * 10})
    assert 10 <= quiz.completion_minutes < 12 and 5 <= cards.completion_minutes < 7


def test_the_same_text_in_two_languages_gets_similar_levels() -> None:
    one, two = text_box(VI * 4), text_box(EN * 4)
    assert abs(one.difficulty_level - two.difficulty_level) <= 1
    assert one.length_level == two.length_level
    assert one.length_words == pytest.approx(two.length_words, rel=0.25)


def test_dense_text_is_harder_and_more_complex() -> None:
    assert difficulty_of(DENSE) > difficulty_of(EN) > 0
    assert text_box(VI * 2).complexity > text_box(EASY).complexity


def test_difficulty_is_compared_with_the_course() -> None:
    hard_course = [features(DENSE)] * 30
    assert difficulty_of(EN, hard_course) < difficulty_of(EN) == difficulty_of(EN, [])


def test_assets_to_know_first_raise_complexity() -> None:
    assert text_box(VI, needs=3).complexity > text_box(VI).complexity


def test_levels_move_to_the_students_own_assets() -> None:
    assert [level_of(n, LENGTH_CUTS) for n in (0, 150, 400, 800, 1500)] == [1, 2, 3, 4, 5]
    short_notes = [float(n) for n in range(1, 201)]  # this student writes short notes
    assert level_of(150, LENGTH_CUTS, short_notes) > level_of(150, LENGTH_CUTS)


def test_real_study_time_calibrates_minutes_and_confidence() -> None:
    assert time_factor_of([]) == 1
    assert 1.8 < time_factor_of([(20, 10)] * 15) <= 2
    assert time_factor_of([(1000, 1)]) < 2  # one odd session
    slow = text_box(VI * 5, time_factor=2.0, timed=20)
    usual = text_box(VI * 5)
    assert slow.completion_minutes == pytest.approx(2 * usual.completion_minutes, abs=0.1)
    assert slow.confidence == 1 and usual.confidence == 0.5


def test_key_terms_are_repeated_or_bold() -> None:
    assert "recursion" not in key_terms(EN) and "function" in key_terms(EN)
    assert "truong hop" in key_terms(VI)
    assert "dong goi" in key_terms("Một lớp có tính **đóng gói** khi giấu trạng thái.")


# --- A10 ----------------------------------------------------------------------------------------


def test_blend() -> None:
    assert blend(None, 4, 0.8) == (4, 0.4)  # only the algorithm
    assert blend(5, 2, 0) == (5, 0.5)  # an algorithm that knows nothing
    assert blend(5, 3, 1) == (4, 1)  # 1 : 1
    assert 4 < blend(5, 3, 0.5)[0] < 5


def test_a_student_who_always_rates_one_higher_is_corrected() -> None:
    bias = learn_bias([(4, 3, 0.9)] * 60)
    assert bias == pytest.approx(1, abs=0.01)
    assert blend(4, 3, 1, bias)[0] == pytest.approx(3, abs=0.01)
    assert learn_bias([(5, 1, 0.5)] * 60) == 0  # unsure measurements teach nothing


# --- A21 part 1 -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "text",
    [
        "asdf jkl sdkfj hjkl qwe zxcv mnbv lkj wqrt",
        "aaaaaaaaaaaaaaaaaaaaaaaa",
        "Lorem ipsum dolor sit amet, consectetur adipiscing elit, sed do eiusmod tempor.",
        "sdkfjhskdjfhksdjfhkjsdhf",
    ],
)
def test_noise_earns_nothing(text: str) -> None:
    assert effort_factor(text) == (0, ["gibberish"])


@pytest.mark.parametrize(
    "text",
    [
        VI,
        EN,
        DENSE,
        "E = mc²",
        "Danh tu chi su vat, dong tu chi hanh dong",  # Vietnamese typed without accents
        "```c\nint mn=0; for(;;) qsrt(xs);\n```",
        "HTTP, TCP, DNS, SQL, HTML, CSS, JSON",
        "apple quả táo, pear quả lê, orange quả cam",
        "Điện trở R = U/I, đơn vị là ôm (Ω)",
    ],
)
def test_real_notes_keep_their_stars(text: str) -> None:
    assert not is_gibberish(text) and effort_factor(text) == (1, [])


def test_repeats_copies_pastes_and_machines() -> None:
    assert effort_factor("Tôi học bài hôm nay. " * 12) == (0, ["repeated"])
    assert effort_factor(VI, others=[VI + " Thêm vài chữ."]) == (0, ["copy"])
    assert effort_factor(VI, others=[EN, EASY])[0] == 1
    long = {"added_chars": 2000}
    assert effort_factor(VI, **long, seconds=5) == (0.3, ["paste"])
    assert effort_factor(VI, **long, seconds=600) == (1, [])
    assert effort_factor(VI, added_chars=100, seconds=1) == (1, [])  # a pasted sentence is fine
    assert effort_factor(VI, created_by="file", **long, seconds=1) == (0.3, ["machine"])
    assert effort_factor(VI, changed_by="ai") == (0.3, ["machine"])


def test_off_topic_is_only_a_hint() -> None:
    cooking = "Nồi **phở bò** cần **xương bò**, **quế hồi**, **hành gừng** và **nước mắm** ngon."
    around = " ".join(
        f"**hàm số {w}**" for w in "bậc nhất hai ba lượng giác mũ log tròn lẻ".split()
    )
    assert is_off_topic(cooking, around) and not is_off_topic(around, around)


# --- In the app -----------------------------------------------------------------------------------


def new_asset(client: TestClient, markdown: str, book_id: int | None = None, **body) -> dict:
    book_id = book_id or client.post(f"{API}/books", json={"name": "OOP"}).json()["id"]
    content = {"format": "text", "markdown": markdown}
    body = {"title": "Ghi chú", "content": content, **body}
    res = client.post(f"{API}/books/{book_id}/assets", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def edit(client: TestClient, asset: dict, markdown: str | None = None, **body) -> dict:
    if markdown is not None:
        body["content"] = {"format": "text", "markdown": markdown}
    res = client.patch(f"{API}/assets/{asset['id']}", json=body)
    assert res.status_code == 200, res.text
    return res.json()


def test_an_asset_is_measured_when_made_and_after_every_edit(signed_in: TestClient) -> None:
    made = new_asset(signed_in, VI)
    first = made["measure"]
    assert first["completion_minutes"] > 0 and first["confidence"] > 0
    assert first["blended_difficulty_level"] == first["difficulty_level"]
    grown = edit(signed_in, made, f"{VI}\n\n{EN}")["measure"]
    assert grown["length_words"] > first["length_words"]
    assert grown["measured_at"] > first["measured_at"]
    renamed = edit(signed_in, made, title="Tên mới")
    assert renamed["version"] == 3 and renamed["measure"] == grown  # the content is the same


def test_the_book_card_shows_the_minutes(signed_in: TestClient) -> None:
    made = new_asset(signed_in, VI * 6)
    card = signed_in.get(f"{API}/books/{made['book_id']}/card").json()
    assert card["minutes_left"] == pytest.approx(made["measure"]["completion_minutes"], abs=0.1)


def test_rating_an_asset_blends_at_once(signed_in: TestClient) -> None:
    made = new_asset(signed_in, EASY)
    rated = edit(signed_in, made, user_rating={"hard": 5, "long": None})
    before, after = made["measure"], rated["measure"]
    assert rated["version"] == 1 and after["difficulty_level"] == before["difficulty_level"]
    assert before["difficulty_level"] < after["blended_difficulty_level"] <= 5
    assert after["blended_length_level"] == before["blended_length_level"]


def test_copies_and_returning_to_an_old_version_are_no_new_work(signed_in: TestClient) -> None:
    made = new_asset(signed_in, f"{VI} {EN}")
    assert made["measure"]["effort_factor"] == 1
    other = signed_in.post(f"{API}/books", json={"name": "B"}).json()["id"]
    copy = signed_in.post(f"{API}/assets/{made['id']}/copy", json={"book_id": other}).json()
    assert copy["measure"]["effort_notes"] == ["copy"]
    signed_in.delete(f"{API}/assets/{copy['id']}")
    edit(signed_in, made, "Ngắn thôi nhé các bạn")
    back = signed_in.post(f"{API}/assets/{made['id']}/versions/1/restore").json()
    assert back["measure"]["effort_factor"] == 0


def test_writing_in_small_steps_is_real_work(signed_in: TestClient) -> None:
    made = new_asset(signed_in, VI)
    for step in range(1, 5):
        before = made["content"]["markdown"]
        made = edit(signed_in, made, f"{before}\nÝ mới số {step} về vòng lặp và biến đếm.")
        assert made["measure"]["effort_factor"] == 1, made["measure"]


def test_a_big_paste_earns_less(signed_in: TestClient) -> None:
    made = new_asset(signed_in, VI)
    with Session(engine) as db:  # the student started ten minutes ago
        db.execute(update(AssetVersionRow).values(created_at=utcnow() - timedelta(minutes=10)))
        db.commit()
    typed = edit(signed_in, made, f"{VI}\n\n{EN}")
    assert typed["measure"]["effort_notes"] == []
    pasted = edit(signed_in, made, f"{VI}\n\n{EN}\n\n{DENSE}", editing_seconds=2)
    assert pasted["measure"]["effort_notes"] == ["paste"]
    assert new_asset(signed_in, DENSE * 2, editing_seconds=1)["measure"]["effort_factor"] < 1


def test_ai_checks_one_asset_in_the_background_and_changes_nothing(signed_in: TestClient) -> None:
    made = new_asset(signed_in, VI)
    asked = []

    def answer(system: str, user: str) -> MeasureProposal:
        asked.append(user)
        return MeasureProposal(difficulty=0.9, complexity=0.9, completion_minutes=60)

    StubClient.register(MeasureProposal, answer)
    assert asked == []  # saving never waits for AI
    with Session(engine) as db:
        user = db.scalars(select(UserRow)).one()
        with no_ai():
            measuring.ai_check(db, user, utcnow())
        assert asked == []
        measuring.ai_check(db, user, utcnow())
        measuring.ai_check(db, user, utcnow())  # the same version is asked about once
        [log] = db.scalars(select(RefereeLogRow))
        assert (log.algorithm, log.outcome) == ("A01", "shadow") and len(asked) == 1
        assert "<source" in asked[0]
        stored = db.get(AssetRow, made["id"]).measure
        assert stored["completion_minutes"] == made["measure"]["completion_minutes"]
