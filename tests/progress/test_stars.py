"""v2 WP09: star rules (A15), milestones (A04) and the door that gives stars (S8)."""

from datetime import UTC, date, datetime, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.db import engine, utcnow
from src.models.schemas import AnswerLogCreate, AnswerSource, Certainty, StarAction, StarLabel
from src.models.tables import (
    AttemptRow,
    CourseRow,
    ExamRow,
    QuestionRow,
    StarEventRow,
    StudyPlanRow,
    StudyPreferencesRow,
    StudySessionRow,
    TaskRow,
    UserRow,
)
from src.planner.service import local_now
from src.practice.answers import record_answer
from src.progress import milestones as a04
from src.progress import star_rules as a15
from src.progress import stars

API = "/api/v1"
NOTE = """Tiến trình là một chương trình đang được thực thi cùng với tài nguyên của nó. Luồng là đơn
vị thực thi nhỏ nhất bên trong một tiến trình. Các luồng trong cùng một tiến trình dùng chung bộ
nhớ, còn hai tiến trình khác nhau có không gian địa chỉ riêng. Bế tắc là tình trạng hai hay nhiều
tiến trình chờ nhau mãi mãi vì mỗi bên giữ tài nguyên mà bên kia cần. Đoạn mã truy cập tài nguyên
dùng chung được gọi là miền găng. Mutex là khóa chỉ cho một luồng vào miền găng tại một thời điểm.
Semaphore là biến đếm dùng để điều khiển số tiến trình được vào miền găng cùng lúc.
Bộ nhớ ảo cho mỗi chương trình thấy một vùng địa chỉ liên tục dù bộ nhớ thật bị chia nhỏ.
Phân trang chia bộ nhớ thành các khung bằng nhau và bảng trang ghi trang nào nằm ở khung nào. Khi
trang cần dùng không có trong bộ nhớ, phần cứng báo lỗi trang và hệ điều hành đọc trang đó từ đĩa.
Thuật toán thay trang chọn trang bị đuổi ra, ví dụ trang lâu nhất chưa được dùng. Nếu chương trình
liên tục gặp lỗi trang thì máy gần như chỉ đọc đĩa, hiện tượng này gọi là trì trệ. Tập làm việc là
những trang mà chương trình dùng trong một khoảng thời gian ngắn vừa qua. """
MORE = """Hệ thống tập tin cất dữ liệu thành các khối trên đĩa. Mỗi tập tin có một nút chỉ mục ghi
quyền truy cập, kích thước và địa chỉ các khối. Thư mục chỉ là một tập tin đặc biệt nối
tên với nút chỉ mục, vì vậy một tập tin có thể có nhiều tên, gọi là liên kết cứng. Liên
kết mềm thì chứa đường dẫn tới tên khác và hỏng khi tên đó bị xóa. Nhật ký ghi trước
những thay đổi sắp làm, nhờ đó sau khi mất điện hệ điều hành làm lại hoặc bỏ phần dang
dở mà không phải quét cả đĩa. Bộ đệm giữ các khối hay dùng trong bộ nhớ chính, nên đọc
lần hai nhanh hơn nhiều so với lần đầu. Ổ cứng thể rắn không có đầu đọc di chuyển, vì
thế giải thuật thang máy dành cho đĩa quay không còn nhiều ích lợi. """


# --- Rules (A15) -------------------------------------------------------------------------------


def test_stars_follow_the_size_and_the_real_work() -> None:
    assert a15.size_stars(60, 20) == 0  # nearly empty
    assert a15.size_stars(6, 400) == 6 and a15.size_stars(900, 9000) == a15.ASSET_MAX
    grow = a15.growth_stars
    assert grow(6, 400, 0, 0, 1, 0) == 6 and grow(6, 400, 0, 0, 0.3, 0) == 1.8
    assert grow(6.1, 401, 6, 400, 1, 6) == 0  # one more word
    assert grow(6, 400, 0.5, 40, 1, 6) == 0  # cut down, then written back
    assert grow(2, 100, 6, 400, 1, 6) == 0  # smaller: nothing is taken back
    assert a15.exam_stars(6, 80, 10) == 4.8
    assert a15.exam_stars(6, 100, 2) == 0 and a15.exam_stars(None, 100, 10) == 0
    assert a15.answer_stars(5, 1, 1) > a15.answer_stars(1, 1, 1) > a15.answer_stars(1, 0.5, 0.5)


def test_the_day_has_a_cap_per_kind_of_action() -> None:
    today = {StarAction.asset_created: 30, StarAction.asset_grown: 7, StarAction.mission_done: 4}
    assert a15.capped(StarAction.asset_created, 10, today) == 3
    assert a15.capped(StarAction.answer_correct, 2, today) == 2
    assert a15.capped(StarAction.answer_correct, 2, {StarAction.answer_correct: 60}) == 0
    assert a15.capped(StarAction.exam_finished, 15, today) == 15


# --- Milestones (A04) --------------------------------------------------------------------------


def test_levels_blend_and_move_slowly() -> None:
    base = (10.0, 20.0, 40.0)
    assert a04.levels([], base) == base  # a new student gets the general levels
    busy = a04.levels([50.0] * 14, base)
    assert busy == (30, 35, 45)  # 14 days weigh as much as the general levels
    assert a04.levels([50.0] * 14, base, before=base) == (11.5, 23, 45)
    low, mid, high = a04.levels([0.1] * 400, base)
    assert 0 < low < mid < high


def test_labels() -> None:
    cuts = (10.0, 20.0, 40.0)
    named = [a04.label(amount, cuts) for amount in (0, 9.9, 10, 25, 40)]
    assert named == [StarLabel.low, StarLabel.low, *list(StarLabel)[1:]]


def test_streak_rests_on_rest_days() -> None:
    today = date(2026, 12, 11)  # a Friday

    def run(amounts: list[float], rest: set[int] = frozenset()) -> int:
        """`amounts[0]` is today, then backwards."""
        totals = {today - timedelta(days=n): x for n, x in enumerate(amounts) if x}
        resting = {today - timedelta(days=n) for n in rest}
        return a04.streak(totals, lambda day: 10, lambda day: day in resting, today)

    assert run([12, 12, 12, 0, 12]) == 3
    assert run([0, 12, 12]) == 2  # today is not over
    assert run([12, 0, 12], rest={1}) == 2  # the rest day breaks nothing
    assert run([12, 50, 12], rest={1}) == 2  # and adds nothing
    assert run([12, 9, 12]) == 1 and run([]) == 0


# --- Giving stars (S8) -------------------------------------------------------------------------


@pytest.fixture
def book_id(signed_in: TestClient) -> int:
    return signed_in.post(f"{API}/books", json={"name": "Hệ điều hành"}).json()["id"]


def note(client: TestClient, book_id: int, text: str, seconds: float = 900) -> dict:
    body = {"title": "Ghi chú", "content": {"format": "text", "markdown": text}}
    res = client.post(f"{API}/books/{book_id}/assets", json=body | {"editing_seconds": seconds})
    assert res.status_code == 201, res.text
    return res.json()


def rewrite(client: TestClient, asset_id: int, text: str) -> None:
    body = {"content": {"format": "text", "markdown": text}, "editing_seconds": 900}
    assert client.patch(f"{API}/assets/{asset_id}", json=body).status_code == 200


def events(action: StarAction | None = None) -> list[StarEventRow]:
    with Session(engine, expire_on_commit=False) as db:
        rows = db.scalars(select(StarEventRow).order_by(StarEventRow.id)).all()
    return [row for row in rows if action is None or row.action == action.value]


def test_an_asset_earns_by_size_and_never_twice(signed_in: TestClient, book_id: int) -> None:
    asset = note(signed_in, book_id, NOTE)
    [made] = events()
    assert made.action == "asset_created" and made.amount > 0
    assert made.book_id == book_id and made.course_id and made.asset_id == asset["id"]
    rewrite(signed_in, asset["id"], NOTE + "Thêm.")
    assert len(events()) == 1
    rewrite(signed_in, asset["id"], NOTE + MORE)
    [grown] = events(StarAction.asset_grown)
    assert grown.amount > 0
    rewrite(signed_in, asset["id"], "Ngắn lại.")
    rewrite(signed_in, asset["id"], MORE + NOTE)
    assert len(events()) == 2
    assert note(signed_in, book_id, MORE + NOTE)["measure"]["effort_factor"] == 0  # a copy
    signed_in.delete(f"{API}/assets/{asset['id']}")
    assert len(events()) == 2  # stars stay
    shown = signed_in.get(f"{API}/books/{book_id}/card").json()
    assert shown["stars"] == pytest.approx(made.amount + grown.amount)


def make_exam(asset_id: int, count: int = 4, title: str = "Đề") -> tuple[int, list[int]]:
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalars(select(UserRow)).one()
        exam = ExamRow(user_id=user.id, title=title, status="ready")
        db.add(exam)
        db.flush()
        rows = [
            QuestionRow(
                exam_id=exam.id, asset_id=asset_id, position=n, type="multiple_choice",
                text=f"Câu {n} là gì?", options=["a", "b", "c", "d"], correct_answer="a",
                explanation="", status="verified",
            )
            for n in range(1, count + 1)
        ]  # fmt: skip
        db.add_all(rows)
        db.commit()
        return exam.id, [row.id for row in rows]


def take(client: TestClient, exam_id: int, marks: dict[int, str]) -> None:
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalars(select(UserRow)).one()
        attempt = AttemptRow(exam_id=exam_id, user_id=user.id, mode="exam")
        db.add(attempt)
        db.commit()
    for question_id, letter in marks.items():
        body = {"question_id": question_id, "answer": letter, "certainty": "sure"}
        assert client.put(f"{API}/attempts/{attempt.id}/answers", json=body).status_code == 200
    assert client.post(f"{API}/attempts/{attempt.id}/submit").status_code == 200


def test_an_exam_gives_its_value_times_the_score(signed_in: TestClient, book_id: int) -> None:
    asset = note(signed_in, book_id, NOTE)
    exam_id, ids = make_exam(asset["id"])
    take(signed_in, exam_id, dict(zip(ids, "aaab", strict=True)))
    [whole] = events(StarAction.exam_finished)
    value = signed_in.get(f"{API}/exams/{exam_id}").json()["star_value"]
    assert whole.amount == pytest.approx(value * 0.75, abs=0.01) and whole.book_id == book_id
    assert len(events(StarAction.answer_correct)) == 3
    take(signed_in, exam_id, dict.fromkeys(ids, "a"))  # again on the same day
    copy_id, copy_ids = make_exam(asset["id"], title="Đề chép")  # the same questions, new rows
    take(signed_in, copy_id, dict.fromkeys(copy_ids, "a"))
    signed_in.delete(f"{API}/exams/{exam_id}")
    signed_in.delete(f"{API}/exams/{copy_id}")
    again_id, again_ids = make_exam(asset["id"])
    take(signed_in, again_id, dict.fromkeys(again_ids[:3], "a"))
    assert len(events(StarAction.exam_finished)) == 1
    assert len(events(StarAction.answer_correct)) <= 4


def test_an_exam_with_two_answers_earns_nothing_for_itself(
    signed_in: TestClient, book_id: int
) -> None:
    exam_id, ids = make_exam(note(signed_in, book_id, NOTE)["id"])
    take(signed_in, exam_id, dict.fromkeys(ids[:2], "a"))
    assert events(StarAction.exam_finished) == []


def test_clearing_a_weak_topic_once_a_month(signed_in: TestClient, book_id: int) -> None:
    asset = note(signed_in, book_id, NOTE)
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalars(select(UserRow)).one()
        for _ in range(2):
            for credit in (0, 0, 0, 0, 1, 1, 1, 1, 1, 1):
                data = AnswerLogCreate(
                    source=AnswerSource.quiz_game,
                    asset_id=asset["id"],
                    credit=credit,
                    certainty=Certainty.sure,
                )
                record_answer(db, user, data)
    [cleared] = events(StarAction.weak_cleared)
    assert cleared.amount == a15.WEAK_CLEARED and cleared.asset_id == asset["id"]


def test_a_mission_earns_once_even_after_a_replan(signed_in: TestClient) -> None:
    today = local_now().date()
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalars(select(UserRow)).one()
        course = CourseRow(user_id=user.id, code="OS", name="Hệ điều hành", color="blue")
        plans = [StudyPlanRow(user_id=user.id, version=n, accepted=True) for n in (1, 2)]
        db.add_all([course, *plans])
        db.flush()
        task = TaskRow(
            user_id=user.id, course_id=course.id, title="Ôn", type="self_study", est_hours=9,
            deadline=utcnow() + timedelta(days=5),
        )  # fmt: skip
        db.add(task)
        db.flush()

        def session(plan: StudyPlanRow, day: date) -> StudySessionRow:
            row = StudySessionRow(
                plan_id=plan.id, task_id=task.id, on_date=day, start=time(8), end=time(9)
            )
            db.add(row)
            return row

        rows = [session(plans[0], today), session(plans[0], today + timedelta(days=1))]
        rows.append(session(plans[1], today))  # the copy a replan makes
        db.commit()
    for row in (rows[0], rows[1], rows[2]):
        res = signed_in.patch(f"{API}/sessions/{row.id}", json={"status": "done"})
        assert res.status_code == 200, res.text
    [mission] = events(StarAction.mission_done)  # not the copy, and not tomorrow's
    assert mission.amount == a15.SESSION_BASE and mission.course_id == course.id


def test_lessons_earn_once(signed_in: TestClient, book_id: int) -> None:
    done = {"words": 900, "prerequisite_links": 1, "ref": "lesson:12", "book_id": book_id}
    with Session(engine) as db:
        user = db.scalars(select(UserRow)).one()
        assert stars.award(db, user, StarAction.lesson_done, done).amount == 6  # 5 length + 1 link
        assert stars.award(db, user, StarAction.lesson_done, done) is None


# --- The week, the streak, new levels ----------------------------------------------------------


def give(db: Session, user: UserRow, days_ago: int, amount: float) -> None:
    at = utcnow() - timedelta(days=days_ago)
    db.add(StarEventRow(user_id=user.id, action="exam_finished", amount=amount, created_at=at))


def test_the_week_and_the_monthly_levels(signed_in: TestClient) -> None:
    empty = signed_in.get(f"{API}/progress/stars").json()
    assert empty["streak"] == 0 and empty["today"]["label"] == "low" and len(empty["days"]) == 7
    assert empty["day_levels"] == list(a04.BASE_DAY)
    with Session(engine, expire_on_commit=False) as db:
        user = db.scalars(select(UserRow)).one()
        for n in range(30):
            give(db, user, n, 60)
        db.commit()
        stars.renew_levels(db, user, utcnow())
        stars.renew_levels(db, user, utcnow())
        [saved] = db.get(StudyPreferencesRow, user.id).star_levels
    shown = signed_in.get(f"{API}/progress/stars").json()
    assert shown["streak"] == 30 and shown["total"] == 1800
    assert shown["today"]["label"] == "excellent"
    assert shown["day_levels"] == saved["day"]
    assert shown["day_levels"][0] == pytest.approx(a04.BASE_DAY[0] * 1.15, abs=0.1)
    before = (date.today() - timedelta(days=14)).isoformat()
    assert signed_in.get(f"{API}/progress/stars?start={before}").json()["week_stars"] == 420


def test_a_day_is_the_local_day(signed_in: TestClient) -> None:
    with Session(engine) as db:
        user = db.scalars(select(UserRow)).one()
        at = datetime(2026, 12, 1, 18, 30, tzinfo=UTC)  # 01:30 the next day in Vietnam
        db.add(StarEventRow(user_id=user.id, action="exam_finished", amount=5, created_at=at))
        db.commit()
        assert list(stars.day_totals(db, user.id)[user.id]) == [date(2026, 12, 2)]


def test_lesson_stars_follow_length_and_links() -> None:
    """Khoa, 2026-12-13: a short introduction earns 1 star, a long linked lesson more."""
    assert a15.lesson_stars(120) == 1  # a short introduction
    assert a15.lesson_stars(900, prerequisite_links=3) == 8  # 5 for length + 3 for links
    assert a15.lesson_stars(5000, prerequisite_links=9, other_links=9) == 9  # 6 + 3 at most
    assert a15.lesson_stars(20) == 0  # an empty or starter box
    assert a15.unit_bonus(10) == 2 and a15.unit_bonus(2) == 1 and a15.unit_bonus(0) == 0
