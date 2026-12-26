"""Schema v2.0 (ADR 0020): every new table round-trips row → schema, and the validators hold.

Each test writes a row through SQLAlchemy, reads it back and validates it with the schema of the
same name, so the two files can never drift apart (AGENTS.md section 4).
"""

from datetime import UTC, date, datetime

import pytest
from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.db import engine
from src.models import schemas as s
from src.models import tables as t

NOW = datetime(2026, 12, 11, 9, 0, tzinfo=UTC)


@pytest.fixture
def db():
    with Session(engine) as session:
        yield session


@pytest.fixture
def base(db):
    """A user, a Course, a Book and one text asset: what most v2 rows hang on."""
    user = t.UserRow(name="An", email="an@example.com", password_hash="x")
    db.add(user)
    db.flush()
    course = t.CourseRow(user_id=user.id, code="UNS", name="Unsorted", unsorted=True)
    db.add(course)
    db.flush()
    book = t.BookRow(user_id=user.id, course_id=course.id, name="OOP")
    db.add(book)
    db.flush()
    asset = t.AssetRow(
        book_id=book.id,
        user_id=user.id,
        format="text",
        title="Classes",
        content={"format": "text", "markdown": "A class is a blueprint."},
    )
    db.add(asset)
    db.flush()
    return {"user": user, "course": course, "book": book, "asset": asset}


def _roundtrip(db, row, schema):
    db.add(row)
    db.flush()
    db.refresh(row)
    return schema.model_validate(row)


# --- Books and assets ---


def test_book_defaults(db, base):
    book = s.Book.model_validate(base["book"])
    assert book.status == s.BookStatus.active
    assert book.source == s.BookSource.manual
    assert book.board == s.BoardState()
    assert book.schedule is False and book.auto_lecture_schedule is True
    assert s.Course.model_validate(base["course"]).unsorted is True


def test_book_board_roundtrip(db, base):
    base["book"].board = {
        "positions": {str(base["asset"].id): {"x": 10, "y": 20}},
        "clusters": [{"id": "c1", "label": "Basics", "asset_ids": [base["asset"].id]}],
    }
    db.flush()
    db.refresh(base["book"])
    book = s.Book.model_validate(base["book"])
    assert book.board.positions[base["asset"].id].x == 10
    assert book.board.clusters[0].asset_ids == [base["asset"].id]


def test_book_member(db, base):
    other = t.UserRow(name="Bo", email="bo@example.com", password_hash="x")
    db.add(other)
    db.flush()
    member = _roundtrip(
        db, t.BookMemberRow(book_id=base["book"].id, user_id=other.id, role="editor"), s.BookMember
    )
    assert member.role == s.BookRole.editor and member.schedule is False


@pytest.mark.parametrize(
    "content",
    [
        {"format": "text", "markdown": "# Title\n$E=mc^2$"},
        {"format": "quiz", "items": [{"question": "2+2?", "answer": "4"}]},
        {
            "format": "comparison",
            "panels": [{"title": "TCP", "details": ["reliable"]}, {"title": "UDP"}],
            "reference_panel": 0,
        },
        {"format": "flashcard", "cards": [{"front": "Encapsulation", "back": "Hiding state"}]},
        {"format": "image", "file_id": None, "ocr_text": "x", "read_by": "ocr"},
        {"format": "video", "url": "https://example.com/v"},
        {"format": "links", "links": [{"url": "https://example.com", "title": "Ex"}]},
    ],
)
def test_every_asset_format_roundtrips(db, base, content):
    row = t.AssetRow(
        book_id=base["book"].id,
        user_id=base["user"].id,
        format=content["format"],
        title="A",
        content=content,
    )
    asset = _roundtrip(db, row, s.Asset)
    assert asset.content.format == content["format"]
    assert asset.version == 1 and asset.ai_notes == [] and asset.measure is None


def test_asset_measure_rating_source_notes(db, base):
    row = base["asset"]
    row.measure = {"length_words": 120, "completion_minutes": 12.5, "confidence": 0.7}
    row.user_rating = {"hard": 4}
    row.source = {"file_id": None, "pages": [3, 4]}
    row.ai_notes = [{"id": "n1", "text": "Example", "created_at": NOW.isoformat()}]
    db.flush()
    db.refresh(row)
    asset = s.Asset.model_validate(row)
    assert asset.measure.completion_minutes == 12.5
    assert asset.user_rating.hard == 4 and asset.user_rating.long is None
    assert asset.source.pages == [3, 4]
    assert asset.ai_notes[0].accepted is False


def test_asset_format_must_match_content():
    with pytest.raises(ValidationError):
        s.Asset.model_validate(
            {
                "id": 1,
                "book_id": 1,
                "user_id": 1,
                "format": "quiz",
                "title": "x",
                "content": {"format": "text", "markdown": "hi"},
                "created_at": NOW,
                "updated_at": NOW,
            }
        )


def test_asset_content_validators():
    with pytest.raises(ValidationError):  # a comparison needs 2 to 4 panels
        s.AssetCreate(title="c", content={"format": "comparison", "panels": [{"title": "one"}]})
    with pytest.raises(ValidationError):  # the reference panel must exist
        s.ComparisonContent(panels=[{}, {}], reference_panel=3)
    with pytest.raises(ValidationError):  # a video needs a file or a link
        s.AssetCreate(title="v", content={"format": "video"})
    with pytest.raises(ValidationError):  # unknown format
        s.AssetCreate(title="x", content={"format": "graph"})
    ok = s.AssetCreate(title="q", content={"format": "quiz", "items": []})
    assert ok.protected is None  # → the Book's protected_default


def test_asset_version_and_link(db, base):
    version = _roundtrip(
        db,
        t.AssetVersionRow(
            asset_id=base["asset"].id,
            version=1,
            title="Classes",
            content=base["asset"].content,
            changed_by="butler",
            changed_by_user_id=base["user"].id,
        ),
        s.AssetVersion,
    )
    assert version.changed_by == s.ChangedBy.butler
    second = t.AssetRow(
        book_id=base["book"].id,
        user_id=base["user"].id,
        format="text",
        title="Objects",
        content={"format": "text", "markdown": "An object is an instance."},
    )
    db.add(second)
    db.flush()
    link = _roundtrip(
        db,
        t.AssetLinkRow(
            book_id=base["book"].id,
            from_asset_id=base["asset"].id,
            to_asset_id=second.id,
            kind="prerequisite",
            label="needed for",
            by="algorithm",
            confidence=0.8,
        ),
        s.AssetLink,
    )
    assert link.kind == s.LinkKind.prerequisite and link.by == s.ChangedBy.algorithm


def test_link_needs_two_assets():
    with pytest.raises(ValidationError):
        s.AssetLinkCreate(from_asset_id=1, to_asset_id=1)


def test_book_create_rejects_naive_deadline():
    with pytest.raises(ValidationError):
        s.BookCreate(name="B", deadline=datetime(2026, 12, 20))
    assert s.BookCreate(name="B").course_id is None  # → the Unsorted Course


def test_book_update_rejects_null_name():
    with pytest.raises(ValidationError):
        s.BookUpdate(name=None)


# --- Stars, answers, mastery ---


def test_star_answer_mastery(db, base):
    star = _roundtrip(
        db,
        t.StarEventRow(
            user_id=base["user"].id, action="asset_created", amount=2, book_id=base["book"].id
        ),
        s.StarEvent,
    )
    assert star.action == s.StarAction.asset_created
    answer = _roundtrip(
        db,
        t.AnswerLogRow(
            user_id=base["user"].id,
            source="quiz_game",
            asset_id=base["asset"].id,
            credit=1,
            certainty="not_sure",
            time_ms=900,
            flags=["maybe_luck"],
            credit_weight=0.5,
        ),
        s.AnswerLog,
    )
    assert answer.flags == [s.AnswerFlag.maybe_luck] and answer.certainty == s.Certainty.not_sure
    mastery = _roundtrip(
        db, t.MasteryStateRow(user_id=base["user"].id, asset_id=base["asset"].id), s.MasteryState
    )
    assert mastery.p_mastered == pytest.approx(0.3) and mastery.weak is False


def test_answer_credit_in_range():
    with pytest.raises(ValidationError):
        s.AnswerLogCreate(source="exam", credit=1.5)


# --- Referee, butler, study time ---


def test_referee_butler_study_time(db, base):
    log = _roundtrip(
        db,
        t.RefereeLogRow(
            user_id=base["user"].id,
            algorithm="A01",
            input_hash="ab" * 32,
            algo_result={"minutes": 12},
            algo_confidence=0.4,
            ai_result={"minutes": 15},
            outcome="shadow",
        ),
        s.RefereeLog,
    )
    assert log.outcome == s.RefereeOutcome.shadow and log.metrics == {}
    action = _roundtrip(
        db,
        t.ButlerActionRow(
            user_id=base["user"].id,
            plan_id="p1",
            action="session.move",
            args={"session_id": 3},
            created_ids={"assets": [base["asset"].id]},
        ),
        s.ButlerAction,
    )
    assert action.status == s.ButlerActionStatus.planned
    assert action.created_ids == {"assets": [base["asset"].id]}
    minutes = _roundtrip(
        db,
        t.StudyTimeEventRow(
            user_id=base["user"].id,
            source="focus_timer",
            on_date=date(2026, 12, 11),
            started_at=NOW,
            ended_at=NOW,
            minutes=25,
        ),
        s.StudyTimeEvent,
    )
    assert minutes.minutes == 25 and minutes.started_at.tzinfo is not None


# --- Lecture and Quiz game ---


def test_lecture_unit_lesson(db, base):
    lecture = _roundtrip(
        db,
        t.LectureRow(
            user_id=base["user"].id,
            course_id=base["course"].id,
            book_ids=[base["book"].id],
            title="OOP lecture",
        ),
        s.Lecture,
    )
    assert lecture.scope == s.LectureScope.personal and lecture.schedule is True
    unit = _roundtrip(
        db,
        t.LectureUnitRow(
            lecture_id=lecture.id, position=0, title="Basics", asset_ids=[base["asset"].id]
        ),
        s.LectureUnit,
    )
    lesson = _roundtrip(
        db,
        t.LectureLessonRow(
            lecture_id=lecture.id, unit_id=unit.id, position=0, title="Classes", asset_ids=[1]
        ),
        s.LectureLesson,
    )
    assert lesson.status == s.LectureLessonStatus.todo


def test_quiz_session_and_review_card(db, base):
    session = _roundtrip(
        db,
        t.QuizSessionRow(user_id=base["user"].id, mode="survival", wrong_streak_limit=3),
        s.QuizSession,
    )
    assert session.mode == s.QuizMode.survival and session.status == s.QuizSessionStatus.preparing
    question = t.QuestionRow(
        exam_id=None,  # a question-bank question: no exam
        book_id=base["book"].id,
        asset_id=base["asset"].id,
        position=0,
        type="short_answer",
        text="What is a class?",
        correct_answer="a blueprint",
        explanation="",
        gen_confidence=0.9,
    )
    db.add(question)
    db.flush()
    card = _roundtrip(
        db, t.ReviewCardRow(user_id=base["user"].id, question_id=question.id), s.ReviewCard
    )
    assert card.state == s.CardState.new and card.due_at is None


def test_quiz_session_max_15_questions():
    with pytest.raises(ValidationError):
        s.QuizSession(id=1, user_id=1, question_ids=list(range(16)), created_at=NOW)


# --- v2.0 columns on v1 tables ---


def test_v1_tables_get_v2_columns(db, base):
    user = s.UserPublic.model_validate(base["user"])
    assert user.ai_enabled is True
    task = t.TaskRow(
        user_id=base["user"].id,
        course_id=base["course"].id,
        title="Lab 3",
        type="lab",
        deadline=NOW,
        est_hours=2,
    )
    db.add(task)
    db.flush()
    db.refresh(task)
    parsed = s.Task.model_validate(task)
    assert parsed.description == "" and parsed.asset_ids == [] and parsed.link_status is None
    plan = t.StudyPlanRow(user_id=base["user"].id, version=1)
    db.add(plan)
    db.flush()
    mission = t.StudySessionRow(
        plan_id=plan.id,
        task_id=None,  # a Book mission has no task
        kind="book",
        book_id=base["book"].id,
        on_date=date(2026, 12, 12),
        start=datetime(2026, 12, 12, 8).time(),
        end=datetime(2026, 12, 12, 9).time(),
    )
    db.add(mission)
    db.flush()
    db.refresh(mission)
    session = s.StudySession.model_validate(mission)
    assert session.kind == s.SessionKind.book and session.task_id is None
    prefs = s.StudyPreferences(user_id=1)
    assert prefs.rest_weekdays == [] and prefs.spare_share == pytest.approx(0.2)
    with pytest.raises(ValidationError):
        s.StudyPreferencesUpdate(rest_weekdays=[7])
    assert s.ExamSettings(target_level=5).target_level == 5
    with pytest.raises(ValidationError):
        s.ExamSettings(target_level=6)


def test_user_update_no_ai_switch():
    assert s.UserUpdate(ai_enabled=False).ai_enabled is False
    with pytest.raises(ValidationError):
        s.UserUpdate(ai_enabled=None)


def test_plan_change_shape():
    change = s.PlanChange(title="OOP", change="moved", from_date=date(2026, 12, 12))
    plan = s.StudyPlan(id=1, user_id=1, version=2, created_at=NOW, sessions=[], changes=[change])
    assert plan.changes[0].change == "moved"
