"""Lecture module: build, rebuild and study a lecture (A12, v2 WP14).

Algorithm first: order, units, lessons, gaps and reuse come from `pattern.py` and the A02 arrows
and groups. AI only writes assets for the gaps nothing in the Course explains (marked `lecture`,
kept only when they are about the gap), explains a spot in the AI column, and writes hints. The
unit quiz and the cram drill are exams from Books (A07, A16, A15). Lessons are planned through
seam S5 (`as_work`).
"""

import re
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.ai.llm import LLMError, get_llm, load_prompt
from src.ai.mode import ai_available
from src.books import organize
from src.books.sharing import allowed
from src.core import jobs
from src.core.errors import AppError
from src.db import utcnow
from src.lecture import pattern
from src.models.schemas import (
    AssetCreate,
    AssetOrigin,
    ChangedBy,
    ExamCreate,
    ExamSettings,
    GuidedHint,
    Lecture,
    LectureCreate,
    LectureLesson,
    LectureLessonStatus,
    LectureUnit,
    LectureUnitView,
    LectureUpdate,
    LectureView,
    LinkKind,
    PlanReason,
    QuestionType,
    SessionKind,
    StarAction,
    TaskStatus,
    TaskType,
    TextContent,
    WorkItem,
)
from src.models.tables import (
    AssetLinkRow,
    AssetRow,
    BookRow,
    ExamRow,
    LectureLessonRow,
    LectureRow,
    LectureUnitRow,
    QuestionRow,
    TaskRow,
    UserRow,
)
from src.retrieval.search import _fold
from src.safeguards.protocol_checks import leaks
from src.safeguards.source_tag import source_tag

DEFAULT_MINUTES = 10.0  # an asset not measured yet
MAX_WRITTEN = 3  # gap assets AI writes in one build
MAX_REUSED = 5
CRAM_QUESTIONS = 10
REBUILD_EVERY = timedelta(minutes=10)
GAP_PROMPT_CHARS = 3000
# The text a new whiteboard Text box starts with (frontend normalizeAssetContent): an empty box,
# not something to teach (B19).
PLACEHOLDER_WORDS = ["key", "concept", "write", "notes", "here", "e", "mc", "2"]


# --- Reading the Books -------------------------------------------------------------------------


def _assets(db: Session, book_ids: list[int]) -> list[AssetRow]:
    rows = db.scalars(
        select(AssetRow)
        .where(AssetRow.book_id.in_(book_ids), AssetRow.deleted_at.is_(None))
        .order_by(AssetRow.book_id, AssetRow.id)
    )
    return [row for row in rows if not _placeholder(row)]


def _placeholder(row: AssetRow) -> bool:
    """A Text box still holding the whiteboard's starter text (B19)."""
    markdown = (row.content or {}).get("markdown") if row.format == "text" else None
    return markdown is not None and re.findall(r"\w+", markdown.lower()) == PLACEHOLDER_WORDS


def _spelled(term: str, texts: list[str]) -> str:
    """The term as the Books write it, accents kept: gaps are found on folded words, so "goc"
    comes back as "gốc" (B19)."""
    for text in texts:
        for word in re.findall(r"\w+", text):
            if _fold(word) == term:
                return word.lower()
    return term


def _minutes(row: AssetRow) -> float:
    return float((row.measure or {}).get("completion_minutes") or DEFAULT_MINUTES)


def _items(db: Session, user: UserRow, rows: list[AssetRow]) -> list[pattern.Item]:
    from src.books.assets import asset_text  # assets import the planner
    from src.progress.mastery import weak_topics

    weak = {topic.asset_id for topic in weak_topics(db, user)}
    found = []
    for row in rows:
        source = row.source or {}
        order = source.get("order")
        found.append(
            (
                row.id,
                row.book_id,
                row.title,
                asset_text(row)[: organize.MAX_TEXT],
                order if order is not None else 10_000 + row.id,
                float((row.measure or {}).get("difficulty") or 0.5),
                _minutes(row),
                row.format,
                row.id in weak,
            )
        )
    return found


def _for_organize(items: list[pattern.Item]) -> list[organize.Item]:
    return [(i[0], i[2], i[3], (), i[4], i[5]) for i in items]


def _arrows(
    db: Session, items: list[pattern.Item], sims: dict[tuple[int, int], float]
) -> list[pattern.Arrow]:
    """Prerequisite arrows of these assets: the stored ones, plus the ones A02 would suggest."""
    ids = [item[0] for item in items]
    stored = db.scalars(
        select(AssetLinkRow).where(
            AssetLinkRow.from_asset_id.in_(ids),
            AssetLinkRow.to_asset_id.in_(ids),
            AssetLinkRow.kind == LinkKind.prerequisite.value,
        )
    ).all()
    found = {(link.from_asset_id, link.to_asset_id): link.confidence for link in stored}
    taken = {frozenset(pair) for pair in found}
    for a, b, kind, _, strength in organize.suggest_arrows(_for_organize(items), sims, taken):
        if kind == LinkKind.prerequisite:
            found.setdefault((a, b), strength)
    return [(a, b, c) for (a, b), c in found.items()]


# --- Gaps: reuse first, then AI ----------------------------------------------------------------


def _defines(row: AssetRow, term: str) -> bool:
    from src.books.assets import asset_text

    return (
        term in organize.defined_terms(asset_text(row))
        or " ".join(organize._words(row.title)) == term
    )


def _reuse(
    db: Session, user: UserRow, course_id: int, book_ids: list[int], gaps: list[str]
) -> dict[str, AssetRow]:
    """An asset of another Book of the Course that explains each gap (A12 step 5)."""
    others = db.scalars(
        select(AssetRow)
        .join(BookRow, BookRow.id == AssetRow.book_id)
        .where(
            BookRow.user_id == user.id,
            BookRow.course_id == course_id,
            BookRow.deleted_at.is_(None),
            AssetRow.deleted_at.is_(None),
            AssetRow.book_id.not_in(book_ids),
        )
        .order_by(AssetRow.id)
    ).all()
    found: dict[str, AssetRow] = {}
    for term in gaps:
        match = next((row for row in others if _defines(row, term)), None)
        if match is not None and len(found) < MAX_REUSED:
            found[term] = match
    return found


def _write(
    db: Session, user: UserRow, book_id: int, term: str, context: str, spelled: str = ""
) -> AssetRow | None:
    """AI writes a short Text box for a gap; kept only when it explains that term (A12 step 6,
    A17 check by key terms). `spelled` is the term with its accents, for the prompt and title."""
    from src.books.assets import create_asset

    spelled = spelled or term
    try:
        text = get_llm().generate_text(
            load_prompt("lecture_gap"),
            f"Concept: {spelled}\n\n{source_tag(context[:GAP_PROMPT_CHARS], file='Book')}",
        )
    except LLMError:
        return None
    if term not in " ".join(organize._words(text)) or len(text.split()) < 15:
        return None
    title = spelled[:1].upper() + spelled[1:]
    body = AssetCreate(title=title[:200], content=TextContent(markdown=text[:20_000]))
    return create_asset(
        db, user, book_id, body, AssetOrigin.lecture, changed_by=ChangedBy.ai, commit=False
    )


# --- Build -------------------------------------------------------------------------------------


def _owned(db: Session, user: UserRow, lecture_id: int) -> LectureRow:
    row = db.get(LectureRow, lecture_id)
    if row is None or row.user_id != user.id:
        raise AppError("NOT_FOUND", "Lecture not found", 404)
    return row


def _visible(db: Session, user: UserRow, lecture_id: int) -> LectureRow:
    """Its maker's, or a shared lecture of Books the user may view (Lecture "Shared Books")."""
    row = db.get(LectureRow, lecture_id)
    if row is not None and row.user_id != user.id and row.scope == "shared":
        books = [db.get(BookRow, b) for b in row.book_ids]
        if books and all(b is not None and allowed(db, user, b, "view") for b in books):
            return row
    return _owned(db, user, lecture_id)


def create(db: Session, user: UserRow, body: LectureCreate) -> LectureView:
    """Make a lecture from 1–10 Books of one Course (Lecture, A12). Commits."""
    from src.books.service import get_book_for

    books = [get_book_for(db, user, book_id) for book_id in dict.fromkeys(body.book_ids)]
    if len({book.course_id for book in books}) != 1:
        raise AppError("VALIDATION_ERROR", "A lecture takes Books of one Course", 422)
    row = LectureRow(
        user_id=user.id,
        course_id=books[0].course_id,
        book_ids=[book.id for book in books],
        title=body.title or books[0].name,
        scope=body.scope.value,
        schedule=True,
    )
    db.add(row)
    db.flush()
    build(db, user, row)
    db.commit()
    _follow(db, user, row)
    return view(db, user, row.id)


def build(db: Session, user: UserRow, row: LectureRow) -> None:
    """Order, units and lessons from the Books as they are now (A12 steps 1–7); lessons already
    done stay done unless their assets changed since. Does not commit."""
    rows = _assets(db, row.book_ids)
    items = _items(db, user, rows)
    sims = organize.similarities(_for_organize(items))
    gaps = pattern.concept_gaps(items)
    by_id = {r.id: r for r in rows}
    reused = _reuse(db, user, row.course_id, row.book_ids, gaps)
    extra = list(dict.fromkeys(reused.values()))
    written: list[AssetRow] = []
    missing = [g for g in gaps if g not in reused]
    if missing and ai_available(user):
        context = "\n\n".join(i[3][:400] for i in items[:8])
        texts = [i[3] for i in items]
        for term in missing[:MAX_WRITTEN]:
            made = _write(db, user, row.book_ids[0], term, context, _spelled(term, texts))
            if made is not None:
                written.append(made)
    if extra or written:
        rows = rows + [r for r in extra + written if r.id not in by_id]
        items = _items(db, user, rows)
        sims = organize.similarities(_for_organize(items))
    arrows = _arrows(db, items, sims)
    for term, asset in [*reused.items(), *((_fold(w.title), w) for w in written)]:
        users = [i[0] for i in items if i[0] != asset.id and term in _fold(i[3])]
        arrows += [(asset.id, other, 1.0) for other in users]  # the explanation comes first
    sequence, broken = pattern.order(items, arrows)
    minutes = {i[0]: i[6] for i in items}
    groups = organize.clusters(_for_organize(items), sims)
    _save(db, row, sequence, groups, minutes, {r.id: r for r in rows})
    row.confidence = pattern.confidence(items, arrows, len(extra), len(written))
    row.built_at = utcnow()
    row.broken = len(broken)  # not stored: for the view right after a build


def _save(
    db: Session,
    row: LectureRow,
    sequence: list[int],
    groups: list[list[int]],
    minutes: dict[int, float],
    assets: dict[int, AssetRow],
) -> None:
    """Replace the units and lessons; say what changed (Lecture "When the Book changes")."""
    old_units = db.scalars(select(LectureUnitRow).where(LectureUnitRow.lecture_id == row.id)).all()
    old = {
        tuple(lesson.asset_ids): lesson
        for lesson in db.scalars(
            select(LectureLessonRow).where(LectureLessonRow.lecture_id == row.id)
        )
    }
    quizzes = {tuple(unit.asset_ids): unit.quiz_question_ids for unit in old_units}
    first_build = row.built_at is None
    db.execute(delete(LectureLessonRow).where(LectureLessonRow.lecture_id == row.id))
    db.execute(delete(LectureUnitRow).where(LectureUnitRow.lecture_id == row.id))
    db.flush()
    changes: list[str] = []
    kept: set[tuple] = set()
    for u, unit_assets in enumerate(pattern.units(sequence, groups, minutes)):
        unit = LectureUnitRow(
            lecture_id=row.id,
            position=u,
            title=assets[unit_assets[0]].title,
            asset_ids=unit_assets,
            quiz_question_ids=quizzes.get(tuple(unit_assets), []),
        )
        db.add(unit)
        db.flush()
        for n, lesson_assets in enumerate(pattern.lessons(unit_assets, minutes)):
            key = tuple(lesson_assets)
            before = old.get(key)
            status, done_at, changed = LectureLessonStatus.todo.value, None, not first_build
            if before is not None:
                kept.add(key)
                changed = False
                status, done_at = before.status, before.done_at
                if done_at is not None and any(
                    _aware(assets[a].updated_at) > _aware(done_at) for a in lesson_assets
                ):
                    status, done_at, changed = LectureLessonStatus.todo.value, None, True
                    changes.append(f"changed: {assets[lesson_assets[0]].title}")
            elif not first_build:
                changes.append(f"new: {assets[lesson_assets[0]].title}")
            db.add(
                LectureLessonRow(
                    lecture_id=row.id,
                    unit_id=unit.id,
                    position=n,
                    title=assets[lesson_assets[0]].title,
                    asset_ids=lesson_assets,
                    status=status,
                    done_at=done_at,
                    changed=changed,
                )
            )
    if not first_build:
        changes += [f"removed: {lesson.title}" for key, lesson in old.items() if key not in kept]
    row.changes = changes


def _aware(moment: datetime) -> datetime:
    from datetime import UTC

    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


@jobs.register("lecture.rebuild", every=REBUILD_EVERY)
def rebuild_changed(db: Session, user: UserRow, now: datetime) -> None:
    """A lecture whose Books changed since it was built is built again and says what changed
    (Lecture "When the Book changes")."""
    rows = db.scalars(select(LectureRow).where(LectureRow.user_id == user.id)).all()
    for row in rows:
        if _changed_since(db, row):
            build(db, user, row)
            db.commit()
            _follow(db, user, row)


def _changed_since(db: Session, row: LectureRow) -> bool:
    built = _aware(row.built_at) if row.built_at else None
    if built is None:
        return True
    in_books = select(AssetRow).where(AssetRow.book_id.in_(row.book_ids))
    for asset in db.scalars(in_books):
        moments = [asset.updated_at, asset.created_at, asset.deleted_at]
        if any(m is not None and _aware(m) > built for m in moments):
            return True
    return False


def _follow(db: Session, user: UserRow, row: LectureRow) -> None:
    """The plan follows a scheduled lecture (seam S10)."""
    from src.planner.service import replan

    if row.schedule:
        replan(db, user, PlanReason.book_changed)


# --- Reading and studying ----------------------------------------------------------------------


def view(db: Session, user: UserRow, lecture_id: int) -> LectureView:
    """A lecture with its units, lessons, the gaps still open and the assets it wrote."""
    row = _visible(db, user, lecture_id)
    units = db.scalars(
        select(LectureUnitRow)
        .where(LectureUnitRow.lecture_id == row.id)
        .order_by(LectureUnitRow.position)
    ).all()
    lessons = db.scalars(
        select(LectureLessonRow)
        .where(LectureLessonRow.lecture_id == row.id)
        .order_by(LectureLessonRow.unit_id, LectureLessonRow.position)
    ).all()
    ids = [a for unit in units for a in unit.asset_ids]
    assets = {a.id: a for a in db.scalars(select(AssetRow).where(AssetRow.id.in_(ids)))}
    shown = []
    for unit in units:
        mine = [LectureLesson.model_validate(x) for x in lessons if x.unit_id == unit.id]
        formats = [assets[a].format for a in unit.asset_ids if a in assets]
        shown.append(
            LectureUnitView(
                unit=LectureUnit.model_validate(unit),
                lessons=mine,
                done=bool(mine) and all(x.status == LectureLessonStatus.done for x in mine),
                needs_practice=not pattern.PRACTICE & set(formats),
            )
        )
    rows = [assets[a] for a in ids if a in assets]
    return LectureView(
        lecture=Lecture.model_validate(row),
        units=shown,
        gaps=pattern.concept_gaps(_items(db, user, rows)),
        written_asset_ids=[a.id for a in rows if a.created_by == AssetOrigin.lecture.value],
        broken_arrows=getattr(row, "broken", 0),
    )


def list_lectures(db: Session, user: UserRow, book_id: int | None = None) -> list[LectureRow]:
    """The student's lectures, newest first; `book_id` = the lectures that use that Book."""
    rows = db.scalars(select(LectureRow).order_by(LectureRow.id.desc())).all()
    mine = []
    for row in rows:
        if row.user_id != user.id:
            if row.scope != "shared":
                continue
            try:
                _visible(db, user, row.id)
            except AppError:
                continue
        if book_id is None or book_id in row.book_ids:
            mine.append(row)
    return mine


def update(db: Session, user: UserRow, lecture_id: int, body: LectureUpdate) -> LectureView:
    """Rename a lecture or switch its scheduling on or off (R21c). Commits."""
    row = _owned(db, user, lecture_id)
    changes = body.model_dump(exclude_unset=True)
    for field, value in changes.items():
        setattr(row, field, value)
    db.commit()
    if "schedule" in changes:
        from src.planner.service import replan

        replan(db, user, PlanReason.book_changed)
    return view(db, user, row.id)


def delete_lecture(db: Session, user: UserRow, lecture_id: int) -> None:
    """Delete a lecture; its assets stay in their Books. Commits."""
    row = _owned(db, user, lecture_id)
    db.delete(row)
    db.commit()
    from src.planner.service import replan

    replan(db, user, PlanReason.book_changed)


def mark_lesson(
    db: Session, user: UserRow, lesson_id: int, status: LectureLessonStatus
) -> LectureLesson:
    """The student marks a lesson done (stars, A15) or not; a unit is done when all its lessons
    are (Lecture "Finished"). Commits."""
    from src.progress import stars

    lesson = db.get(LectureLessonRow, lesson_id)
    if lesson is None:
        raise AppError("NOT_FOUND", "Lesson not found", 404)
    row = _owned(db, user, lesson.lecture_id)
    lesson.status = status.value
    lesson.done_at = utcnow() if status == LectureLessonStatus.done else None
    lesson.changed = False
    db.flush()
    if status == LectureLessonStatus.done:
        stars.award(db, user, StarAction.lesson_done, _size(db, lesson, f"lesson:{lesson.id}"))
        siblings = db.scalars(
            select(LectureLessonRow).where(LectureLessonRow.unit_id == lesson.unit_id)
        ).all()
        if all(x.status == LectureLessonStatus.done.value for x in siblings):
            from src.progress import star_rules

            unit = db.get(LectureUnitRow, lesson.unit_id)
            worth = 0
            book_id = None
            for sibling in siblings:
                size = _size(db, sibling, "")
                book_id = book_id or size["book_id"]
                worth += star_rules.lesson_stars(
                    size["words"], size["prerequisite_links"], size["other_links"]
                )
            bonus = {"lesson_stars": worth, "ref": f"unit:{unit.id}", "book_id": book_id}
            stars.award(db, user, StarAction.unit_done, bonus)
    db.commit()
    _follow(db, user, row)
    return LectureLesson.model_validate(lesson)


def _size(db: Session, lesson: LectureLessonRow, ref: str) -> dict[str, Any]:
    """What a lesson's stars are made of (A15): its words and the arrows touching its assets."""
    from src.books.assets import asset_text

    ids = list(lesson.asset_ids or [])
    assets = db.scalars(select(AssetRow).where(AssetRow.id.in_(ids))).all() if ids else []
    links = (
        db.scalars(
            select(AssetLinkRow).where(
                AssetLinkRow.from_asset_id.in_(ids) | AssetLinkRow.to_asset_id.in_(ids)
            )
        ).all()
        if ids
        else []
    )
    prerequisite = sum(1 for link in links if link.kind == LinkKind.prerequisite.value)
    return {
        "words": sum(len(asset_text(a).split()) for a in assets if not _placeholder(a)),
        "prerequisite_links": prerequisite,
        "other_links": len(links) - prerequisite,
        "ref": ref,
        "book_id": assets[0].book_id if assets else None,
    }


# --- Unit quiz, cram drill ---------------------------------------------------------------------


def unit_quiz(db: Session, user: UserRow, unit_id: int) -> ExamRow:
    """A short practice exam from the unit's assets, more on weak ones (A07, A08); it never
    blocks the unit. Commits."""
    from src.exams import from_books

    unit = db.get(LectureUnitRow, unit_id)
    if unit is None:
        raise AppError("NOT_FOUND", "Unit not found", 404)
    _owned(db, user, unit.lecture_id)
    body = ExamCreate(
        title=f"Quiz: {unit.title}"[:120],
        source_asset_ids=list(unit.asset_ids),
        settings=ExamSettings(num_questions=pattern.UNIT_QUIZ_N, types=_quiz_types()),
    )
    exam = from_books.create(db, user, body)
    unit.quiz_question_ids = [
        q.id for q in db.scalars(select(QuestionRow).where(QuestionRow.exam_id == exam.id))
    ]
    db.commit()
    return exam


def _quiz_types() -> list[QuestionType]:
    return [QuestionType.multiple_choice, QuestionType.true_false, QuestionType.fill_blank]


def cram_drill(db: Session, user: UserRow, lecture_id: int) -> ExamRow:
    """A fast review before the Course's next exam: weak assets of the lecture first, then the
    Book the exam task links to, then the rest (Lecture "Cram drill"). Commits."""
    from src.exams import from_books
    from src.progress.mastery import weak_topics

    row = _owned(db, user, lecture_id)
    lecture_assets = [a.id for a in _assets(db, row.book_ids)]
    weak = [t.asset_id for t in weak_topics(db, user) if t.asset_id in set(lecture_assets)]
    exam_task = db.scalars(
        select(TaskRow)
        .where(
            TaskRow.user_id == user.id,
            TaskRow.course_id == row.course_id,
            TaskRow.type == TaskType.exam.value,
            TaskRow.status != TaskStatus.done.value,
            TaskRow.deadline > utcnow(),
        )
        .order_by(TaskRow.deadline)
    ).first()
    linked = list(exam_task.asset_ids or []) if exam_task else []
    chosen = list(dict.fromkeys([*weak, *linked, *lecture_assets]))[:200]
    if not chosen:
        raise AppError("NOT_ENOUGH_CONTENT", "This lecture has no assets yet", 422)
    title = f"Cram: {exam_task.title if exam_task else row.title}"[:120]
    body = ExamCreate(
        title=title,
        source_asset_ids=chosen,
        settings=ExamSettings(num_questions=CRAM_QUESTIONS, types=_quiz_types()),
    )
    return from_books.create(db, user, body)


# --- Guided solving and "explain this spot" ----------------------------------------------------

HINT_TEXT = {
    "en": {
        1: "Look again at “{where}”. What does the question ask for, in one word?",
        2: "The answer starts with: {start} …",
        3: "Answer: {answer}\n\n{explanation}",
    },
    "vi": {
        1: "Xem lại “{where}”. Câu hỏi đang hỏi điều gì, trong một từ?",
        2: "Đáp án bắt đầu bằng: {start} …",
        3: "Đáp án: {answer}\n\n{explanation}",
    },
}


def _question(db: Session, user: UserRow, question_id: int) -> QuestionRow:
    question = db.get(QuestionRow, question_id)
    exam = db.get(ExamRow, question.exam_id) if question and question.exam_id else None
    book = db.get(BookRow, question.book_id) if question and question.book_id else None
    mine = (exam is not None and exam.user_id == user.id) or (
        book is not None and allowed(db, user, book, "view")
    )
    if question is None or not mine:
        raise AppError("NOT_FOUND", "Question not found", 404)
    return question


def guided_hint(db: Session, user: UserRow, question_id: int, step: int) -> GuidedHint:
    """Guided solving: step 1 a hint, step 2 a partial step, step 3 the full solution. AI writes
    steps 1–2 when it is on; a hint that gives the answer away is replaced by the rule hint
    (Lecture "Guided solving", `protocol_checks.leaks`)."""
    question = _question(db, user, question_id)
    texts = HINT_TEXT.get(user.language, HINT_TEXT["en"])
    answer = question.correct_answer or ""
    if step == 3:
        text = texts[3].format(answer=answer, explanation=question.explanation or "").strip()
        return GuidedHint(question_id=question.id, step=3, text=text, final=True, by_ai=False)
    asset = db.get(AssetRow, question.asset_id) if question.asset_id else None
    where = asset.title if asset else (question.topic or "your notes")
    words = answer.split()
    start = " ".join(words[: max(1, len(words) // 2)]) if len(words) > 1 else answer[:1]
    rule = texts[step].format(where=where, start=start)
    if ai_available(user):
        try:
            text = get_llm().generate_text(
                load_prompt("guided_hint"),
                f"Step: {step}\nQuestion: {question.text}\nWhere it is taught: {where}",
            )
        except LLMError:
            text = ""
        if text.strip() and not leaks(text, answer) and _fold(answer) not in _fold(text):
            return GuidedHint(question_id=question.id, step=step, text=text.strip(), final=False,
                              by_ai=True)  # fmt: skip
    return GuidedHint(question_id=question.id, step=step, text=rule, final=False, by_ai=False)


def explain(db: Session, user: UserRow, asset_id: int, selection: str, question: str) -> AssetRow:
    """ "I don't understand this": AI explains the selected spot in the asset's AI column, with
    the spot highlighted; the content itself never changes (Lecture step 8). Commits."""
    from src.books.assets import asset_text, get_asset_for

    asset = get_asset_for(db, user, asset_id)
    if " ".join(_fold(selection).split()) not in " ".join(_fold(asset_text(asset)).split()):
        raise AppError("VALIDATION_ERROR", "Select text that is in this asset", 422)
    if not ai_available(user):
        raise AppError("AI_UNAVAILABLE", "The AI is off: explanations need it", 503)
    try:
        text = get_llm().generate_text(
            load_prompt("explain_spot"),
            f"{source_tag(asset_text(asset)[:GAP_PROMPT_CHARS], file=asset.title)}\n\n"
            f"Spot: {selection}\nQuestion: {question or 'Explain this simply.'}",
        )
    except LLMError as exc:
        raise AppError("AI_UNAVAILABLE", "The AI could not explain this now", 503) from exc
    notes = list(asset.ai_notes or [])
    notes.append(
        {
            "id": f"explain-{len(notes) + 1}-{int(utcnow().timestamp())}",
            "text": text.strip()[:20_000] or "…",
            "highlight": selection[:2000],
            "created_at": utcnow().isoformat(),
            "accepted": False,
        }
    )
    asset.ai_notes = notes
    db.commit()
    return asset


# --- Seam S5 -----------------------------------------------------------------------------------


def as_work(db: Session, user: UserRow, items: list[WorkItem]) -> list[WorkItem]:
    """Lessons into the planner: a lecture with `schedule` on whose Books include a chosen one
    replaces those Books' work items by one item in lecture order, without the lessons already
    done (Lecture "Scheduling", R21c)."""
    by_book = {item.book_id: item for item in items if item.task_id is None and item.book_id}
    rows = db.scalars(
        select(LectureRow).where(LectureRow.user_id == user.id, LectureRow.schedule.is_(True))
    ).all()
    taken: set[int] = set()
    added: list[WorkItem] = []
    for row in rows:
        chosen = [b for b in row.book_ids if b in by_book and b not in taken]
        books = {b.id: b for b in db.scalars(select(BookRow).where(BookRow.id.in_(chosen)))}
        chosen = [b for b in chosen if books[b].auto_lecture_schedule]
        if not chosen:
            continue
        open_assets = [
            a
            for lesson in db.scalars(
                select(LectureLessonRow)
                .join(LectureUnitRow, LectureUnitRow.id == LectureLessonRow.unit_id)
                .where(
                    LectureLessonRow.lecture_id == row.id,
                    LectureLessonRow.status != LectureLessonStatus.done.value,
                )
                .order_by(LectureUnitRow.position, LectureLessonRow.position)
            )
            for a in lesson.asset_ids
        ]
        known = {p.asset_id: p for b in chosen for p in by_book[b].parts}
        parts = [known[a] for a in open_assets if a in known]
        if not parts:
            continue
        first = by_book[chosen[0]]
        deadlines = [by_book[b].deadline for b in chosen if by_book[b].deadline is not None]
        added.append(
            first.model_copy(
                update={
                    "kind": SessionKind.lesson,
                    "title": row.title,
                    "parts": parts,
                    "minutes": max(30, round(sum(p.minutes for p in parts))),
                    "deadline": min(deadlines) if deadlines else None,
                }
            )
        )
        taken |= set(chosen)
    kept = [item for item in items if not (item.task_id is None and item.book_id in taken)]
    return kept + added
