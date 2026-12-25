"""Lecture module: AI-authored curriculum, lazy lesson writing, highlight-to-explain and study
tools (A12, v2.20).

Two-step AI pipeline:
1. Creating or updating a lecture requires AI (`503 AI_UNAVAILABLE` when AI is off): AI reads
   compact summaries of the Books' assets (pre-ordered by prerequisites) and returns a structured
   `LectureOutline` (Units with summaries, Lessons with titles, objectives, source `asset_ids`
   and genuine `missing_concepts`). Deterministic validation keeps only valid asset IDs and
   ensures no substantive asset is dropped.
2. Opening a lesson lazily calls AI (`generate_lesson`) to author rich Markdown study content
   grounded in that lesson's source assets and cached on `LectureLessonRow`. Students can
   highlight any text in the lesson to ask for an explanation (`explain_lesson`), saved in
   `lesson.ai_notes`.
3. When source Books change after `built_at`, lectures are flagged `outdated = True` with change
   details (zero AI calls) so the student can click one Update button to rebuild.

Unit quiz, cram drill, guided solving, stars and seam S5 (`as_work`) stay connected through each
lesson's grounded `asset_ids`.
"""

import re
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, LLMError, get_llm, load_prompt
from src.ai.mode import ai_available
from src.auth import ai_key
from src.books import organize
from src.books.access import allowed
from src.core import jobs
from src.core.errors import AppError
from src.db import utcnow
from src.lecture import pattern
from src.models.schemas import (
    ExamCreate,
    ExamSettings,
    GuidedHint,
    Lecture,
    LectureCreate,
    LectureLesson,
    LectureLessonStatus,
    LectureOutline,
    LectureUnit,
    LectureUnitCreate,
    LectureUnitUpdate,
    LectureUnitView,
    LectureUpdate,
    LectureView,
    LessonAssetMove,
    LessonUpdate,
    LinkKind,
    PlanReason,
    QuestionType,
    SessionKind,
    StarAction,
    TaskStatus,
    TaskType,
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
MAX_REUSED = 5
CRAM_QUESTIONS = 10
REBUILD_EVERY = timedelta(minutes=10)
GAP_PROMPT_CHARS = 3000
OUTLINE_MAX_ASSETS = 50
OUTLINE_EXCERPT_CHARS = 220
LESSON_ASSET_CHARS = 3000
LESSON_TOTAL_CHARS = 6500
LONG_CALL_TIMEOUT_S = 90.0  # floor for long outline/lesson calls even if .env keeps 20s
# The text a new whiteboard Text box starts with (frontend normalizeAssetContent): an empty box,
# not something to teach (B19).
PLACEHOLDER_WORDS = ["key", "concept", "write", "notes", "here", "e", "mc", "2"]
_FENCE_LINE = re.compile(r"^\s*(?:`{3,}|~{3,})[^\n]*$", re.M)
_TABLE_SEP_LINE = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(?:\|\s*:?-{2,}:?\s*)+\|?\s*$", re.M)
_LIST_PREFIX = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+(?:\[[ xX]\]\s+)?", re.M)
_ASSET_CITE = re.compile(r"\[Asset\s*#(\d+)\]", re.I)
_MD_LINK = re.compile(r"\[([^\]]+)\]\([^)]+\)")
_MD_INLINE_DELIM = re.compile(r"(?:`+|\$\$|\$|\\\[|\\\]|\\\(|\\\)|\*\*|__|~~|\*)")
_MD_STRUCT_SEP = re.compile(r"[#>|]+")
_FENCE = re.compile(r"^\s*```(?:markdown|md)?\s*\n(.*?)\n```\s*$", re.S)


# --- AI helpers --------------------------------------------------------------------------------


def _require_ai(user: UserRow, action: str = "create a lecture") -> None:
    """Refuse lecture generation when AI is turned off (No-AI mode)."""
    if not ai_available(user):
        raise AppError(
            "AI_UNAVAILABLE",
            f"AI is turned off. Please enable AI in Settings to {action}.",
            503,
            {"reason": "disabled"},
        )


def _llm(db: Session, user: UserRow, *, hard: bool = False) -> LLMClient:
    """Return the user's own key client if set, else the configured (or hard-tier) LLM client.
    For long writing calls (`hard=True`), ensure at least LONG_CALL_TIMEOUT_S even if `.env`
    still sets a short `LLM_TIMEOUT_S=20`."""
    user_key = ai_key.chat_key(db, user)
    if user_key:
        client = get_llm(user_key=user_key)
    elif hard:
        try:
            client = get_llm(tier="hard")
        except TypeError:
            client = get_llm()
    else:
        client = get_llm()
    if hard:
        _raise_timeout_floor(client, LONG_CALL_TIMEOUT_S)
    return client


def _raise_timeout_floor(client: LLMClient, seconds: float) -> None:
    """Ensure long lecture calls don't get cut at 20s when `.env` overrides LLM_TIMEOUT_S."""
    cur = getattr(client, "_timeout", None)
    if isinstance(cur, int | float) and cur < seconds:
        client._timeout = seconds  # type: ignore[attr-defined]
    for child in getattr(client, "clients", ()):
        _raise_timeout_floor(child, seconds)


def _plain_fold(text: str) -> str:
    """Strip Markdown structure & inline formatting without injecting spaces next to punctuation,
    then fold accents/whitespace so browser text selections always match stored Markdown."""
    s = text or ""
    s = _FENCE_LINE.sub(" ", s)
    s = _TABLE_SEP_LINE.sub(" ", s)
    s = _LIST_PREFIX.sub(" ", s)
    s = _ASSET_CITE.sub(r"Asset #\1", s)
    s = _MD_LINK.sub(r"\1", s)
    s = _MD_INLINE_DELIM.sub("", s)
    s = _MD_STRUCT_SEP.sub(" ", s)
    return " ".join(_fold(s).split())


def _strip_fence(text: str) -> str:
    """Remove an accidental outer ```markdown ... ``` wrapper from LLM output."""
    m = _FENCE.match(text.strip())
    return m.group(1).strip() if m else text.strip()


# --- Reading the Books -------------------------------------------------------------------------


def _assets(db: Session, book_ids: list[int]) -> list[AssetRow]:
    rows = db.scalars(
        select(AssetRow)
        .where(AssetRow.book_id.in_(book_ids), AssetRow.deleted_at.is_(None))
        .order_by(AssetRow.book_id, AssetRow.id)
    )
    return [row for row in rows if not _placeholder(row)]


def _placeholder(row: AssetRow) -> bool:
    """Empty or starter-placeholder cards that should not be pulled into lectures (B19)."""
    content = row.content or {}
    fmt = row.format
    if fmt == "text":
        markdown = str(content.get("markdown") or "")
        if not markdown.strip():
            return True
        return re.findall(r"\w+", markdown.lower()) == PLACEHOLDER_WORDS
    if fmt == "flashcard":
        return not content.get("cards")
    if fmt == "quiz":
        return not content.get("items")
    if fmt == "comparison":
        return not content.get("panels")
    if fmt == "image":
        has_ocr = bool(str(content.get("ocr_text") or "").strip())
        has_diag = any(str(x).strip() for x in (content.get("diagram_lines") or []))
        return not content.get("file_id") and not has_ocr and not has_diag
    if fmt == "video":
        return not content.get("file_id") and not str(content.get("url") or "").strip()
    if fmt == "links":
        return not content.get("links")
    if fmt == "file":
        return (
            not content.get("file_id")
            and not str(content.get("filename") or "").strip()
            and not str(content.get("description") or "").strip()
        )
    return False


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


# --- AI Outline & Validation -------------------------------------------------------------------


def _outline_prompt(
    user: UserRow,
    books: list[BookRow],
    ordered_items: list[pattern.Item],
    arrows: list[pattern.Arrow],
) -> str:
    """Compact input for `lecture_outline.md` (pre-ordered by prerequisites)."""
    lines = [
        f"Student level: {getattr(user, 'learner_level', None) or 'university'}",
        f"Student language: {user.language or 'en'}",
        "Source Books: " + ", ".join(b.name for b in books),
    ]
    if arrows:
        arrow_text = ", ".join(f"{a} -> {b}" for a, b, _ in arrows[:40])
        lines.append(f"Prerequisite arrows (from -> to): {arrow_text}")
    lines.append("")
    for idx, item in enumerate(ordered_items[:OUTLINE_MAX_ASSETS], start=1):
        aid, _, title, text, _, diff, mins, fmt, is_weak = item
        safe_title = (title or f"Asset {aid}").replace('"', "'").replace("\n", " ")[:160]
        excerpt = " ".join((text or "").split())[:OUTLINE_EXCERPT_CHARS]
        weak_flag = "yes" if is_weak else "no"
        lines.append(
            f'<asset id="{aid}" title="{safe_title}" order="{idx}" format="{fmt}" '
            f'difficulty="{diff:.2f}" minutes="{round(mins)}" weak="{weak_flag}">\n'
            f"{excerpt}\n</asset>"
        )
    return "\n".join(lines)


def _normalize_outline(
    outline: LectureOutline,
    sequence: list[int],
    assets: dict[int, AssetRow],
    minutes: dict[int, float],
) -> list[dict[str, Any]]:
    """Validate AI outline: drop invented/duplicate asset IDs and ensure no asset is missed."""
    valid = set(assets)
    seen: set[int] = set()
    clean_units: list[dict[str, Any]] = []

    for unit in outline.units:
        clean_lessons: list[dict[str, Any]] = []
        for lesson in unit.lessons:
            kept: list[int] = []
            for aid in lesson.asset_ids:
                if aid in valid and aid not in seen:
                    seen.add(aid)
                    kept.append(aid)
            if not kept:
                continue
            est = lesson.estimated_minutes or max(
                5, round(sum(minutes.get(a, DEFAULT_MINUTES) for a in kept))
            )
            missing = [c.strip()[:120] for c in (lesson.missing_concepts or []) if c.strip()][:5]
            clean_lessons.append(
                {
                    "title": lesson.title.strip()[:200] or assets[kept[0]].title[:200],
                    "objective": (lesson.objective or "").strip()[:500],
                    "asset_ids": kept,
                    "estimated_minutes": max(5, min(180, int(est))),
                    "missing_concepts": missing,
                }
            )
        if not clean_lessons:
            continue
        unit_assets = [a for ls in clean_lessons for a in ls["asset_ids"]]
        clean_units.append(
            {
                "title": unit.title.strip()[:200] or assets[unit_assets[0]].title[:200],
                "summary": (unit.summary or "").strip()[:500],
                "asset_ids": unit_assets,
                "lessons": clean_lessons,
            }
        )

    # Any substantive asset AI left out is appended so nothing from the Book is silently lost.
    missed = [aid for aid in sequence if aid in valid and aid not in seen]
    if missed:
        extra_lesson = {
            "title": assets[missed[0]].title[:200],
            "objective": "",
            "asset_ids": missed,
            "estimated_minutes": max(
                5, min(180, round(sum(minutes.get(a, DEFAULT_MINUTES) for a in missed)))
            ),
            "missing_concepts": [],
        }
        if clean_units:
            clean_units[-1]["lessons"].append(extra_lesson)
            clean_units[-1]["asset_ids"].extend(missed)
        else:
            clean_units.append(
                {
                    "title": assets[missed[0]].title[:200],
                    "summary": "",
                    "asset_ids": missed,
                    "lessons": [extra_lesson],
                }
            )
    return clean_units


# --- Build & Outdated Flag ---------------------------------------------------------------------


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
    """Make a lecture from 1–10 Books of one Course (AI outline or flat Book text list). Commits."""
    from src.books.service import get_book_for

    if body.use_ai:
        _require_ai(user, "create a lecture")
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
        ai_structured=bool(body.use_ai),
        outdated=False,
    )
    db.add(row)
    db.flush()
    if body.use_ai:
        build(db, user, row, custom_title=bool(body.title))
    else:
        build_manual(db, row)
    db.commit()
    _follow(db, user, row)
    return view(db, user, row.id)


def _text_assets_in_order(db: Session, book_ids: list[int]) -> list[AssetRow]:
    """Book cards from `book_ids` in their Book order, keeping `ai_build` chapter placeholders."""
    rank = {bid: idx for idx, bid in enumerate(book_ids)}
    rows = db.scalars(
        select(AssetRow).where(
            AssetRow.book_id.in_(book_ids),
            AssetRow.deleted_at.is_(None),
        )
    ).all()
    kept = [r for r in rows if not _placeholder(r)]
    kept.sort(
        key=lambda r: (
            rank.get(r.book_id, 999),
            (r.source or {}).get("order")
            if isinstance((r.source or {}).get("order"), int | float)
            else 10_000 + r.id,
            r.id,
        )
    )
    return kept


MANUAL_GROUPED_FORMATS = frozenset({"flashcard", "quiz", "links", "file"})


def build_manual(db: Session, row: LectureRow) -> None:
    """Create a 1-group lesson list without AI, grouping small practice/resource cards."""
    text_rows = _text_assets_in_order(db, row.book_ids)
    db.execute(delete(LectureLessonRow).where(LectureLessonRow.lecture_id == row.id))
    db.execute(delete(LectureUnitRow).where(LectureUnitRow.lecture_id == row.id))
    db.flush()

    unit = LectureUnitRow(
        lecture_id=row.id,
        position=0,
        title=row.title[:200],
        summary="",
        asset_ids=[r.id for r in text_rows],
        quiz_question_ids=[],
    )
    db.add(unit)
    db.flush()
    main_rows = [a for a in text_rows if a.format not in MANUAL_GROUPED_FORMATS]
    grouped_rows = [a for a in text_rows if a.format in MANUAL_GROUPED_FORMATS]
    for pos, asset in enumerate(main_rows):
        db.add(
            LectureLessonRow(
                lecture_id=row.id,
                unit_id=unit.id,
                position=pos,
                title=(asset.title or f"Lesson {pos + 1}")[:200],
                objective="",
                asset_ids=[asset.id],
                estimated_minutes=max(5, min(180, round(_minutes(asset)))),
                missing_concepts=[],
                content_markdown=None,
                ai_supplement_markdown=None,
                ai_notes=[],
                generated_at=None,
                status=LectureLessonStatus.todo.value,
                done_at=None,
                changed=False,
            )
        )
    if grouped_rows:
        grouped_title = (
            grouped_rows[0].title
            if len(grouped_rows) == 1 and grouped_rows[0].title
            else "Practice & Resources"
        )
        total_min = sum(_minutes(a) for a in grouped_rows)
        db.add(
            LectureLessonRow(
                lecture_id=row.id,
                unit_id=unit.id,
                position=len(main_rows),
                title=grouped_title[:200],
                objective="",
                asset_ids=[a.id for a in grouped_rows],
                estimated_minutes=max(5, min(180, round(total_min))),
                missing_concepts=[],
                content_markdown=None,
                ai_supplement_markdown=None,
                ai_notes=[],
                generated_at=None,
                status=LectureLessonStatus.todo.value,
                done_at=None,
                changed=False,
            )
        )
    row.ai_structured = False
    row.confidence = 1.0
    row.outdated = False
    row.changes = []
    row.built_at = utcnow()
    row.broken = 0


def _sync_unit_assets(db: Session, unit: LectureUnitRow) -> None:
    lessons = db.scalars(
        select(LectureLessonRow)
        .where(LectureLessonRow.unit_id == unit.id)
        .order_by(LectureLessonRow.position, LectureLessonRow.id)
    ).all()
    for idx, ls in enumerate(lessons):
        ls.position = idx
    unit.asset_ids = [aid for ls in lessons for aid in (ls.asset_ids or [])]


def _sync_manual_books(db: Session, row: LectureRow) -> None:
    """Sync new/removed text cards into a manual lecture while preserving user-created groups."""
    text_rows = _text_assets_in_order(db, row.book_ids)
    valid_ids = {r.id for r in text_rows}
    units = list(
        db.scalars(
            select(LectureUnitRow)
            .where(LectureUnitRow.lecture_id == row.id)
            .order_by(LectureUnitRow.position, LectureUnitRow.id)
        ).all()
    )
    if not units:
        default_unit = LectureUnitRow(
            lecture_id=row.id,
            position=0,
            title=row.title[:200],
            summary="",
            asset_ids=[],
            quiz_question_ids=[],
        )
        db.add(default_unit)
        db.flush()
        units = [default_unit]

    lessons = list(
        db.scalars(
            select(LectureLessonRow)
            .where(LectureLessonRow.lecture_id == row.id)
            .order_by(LectureLessonRow.unit_id, LectureLessonRow.position, LectureLessonRow.id)
        ).all()
    )
    known_ids: set[int] = set()
    for ls in lessons:
        kept = [aid for aid in (ls.asset_ids or []) if aid in valid_ids]
        if not kept:
            db.delete(ls)
            continue
        ls.asset_ids = kept
        ls.changed = False
        known_ids.update(kept)

    target_unit = units[0]
    next_pos = (
        db.scalar(
            select(LectureLessonRow.position)
            .where(LectureLessonRow.unit_id == target_unit.id)
            .order_by(LectureLessonRow.position.desc())
        )
        or -1
    ) + 1
    for asset in text_rows:
        if asset.id in known_ids:
            continue
        db.add(
            LectureLessonRow(
                lecture_id=row.id,
                unit_id=target_unit.id,
                position=next_pos,
                title=(asset.title or f"Lesson {next_pos + 1}")[:200],
                objective="",
                asset_ids=[asset.id],
                estimated_minutes=max(5, min(180, round(_minutes(asset)))),
                missing_concepts=[],
                content_markdown=None,
                ai_supplement_markdown=None,
                ai_notes=[],
                generated_at=None,
                status=LectureLessonStatus.todo.value,
                done_at=None,
                changed=False,
            )
        )
        next_pos += 1

    db.flush()
    for unit in units:
        _sync_unit_assets(db, unit)
    row.outdated = False
    row.changes = []
    row.built_at = utcnow()


def rebuild_lecture(db: Session, user: UserRow, lecture_id: int) -> LectureView:
    """Rebuild an AI lecture outline or sync a manual lecture's text list without AI. Commits."""
    row = _owned(db, user, lecture_id)
    if row.ai_structured:
        build(db, user, row)
    else:
        _sync_manual_books(db, row)
    db.commit()
    _follow(db, user, row)
    return view(db, user, lecture_id)


def build(db: Session, user: UserRow, row: LectureRow, *, custom_title: bool = True) -> None:
    """Build or update the lecture outline with AI (step 1 of the 2-step pipeline). Does not commit.

    Raises 503 AI_UNAVAILABLE if AI is switched off or fails. Clears `outdated` and `changes`.
    """
    _require_ai(user, "create or update a lecture")
    rows = _assets(db, row.book_ids)
    if not rows:
        _save_outline(db, row, [], {})
        row.confidence = 0.0
        row.outdated = False
        row.changes = []
        row.built_at = utcnow()
        row.broken = 0
        return

    items = _items(db, user, rows)
    sims = organize.similarities(_for_organize(items))
    # Reuse helpful definitions already written in another Book of the same Course (no Book spam).
    gaps = pattern.concept_gaps(items)
    by_id = {r.id: r for r in rows}
    reused = _reuse(db, user, row.course_id, row.book_ids, gaps)
    extra = list(dict.fromkeys(reused.values()))
    if extra:
        rows = rows + [r for r in extra if r.id not in by_id]
        by_id = {r.id: r for r in rows}
        items = _items(db, user, rows)
        sims = organize.similarities(_for_organize(items))

    arrows = _arrows(db, items, sims)
    for term, asset in reused.items():
        users = [i[0] for i in items if i[0] != asset.id and term in _fold(i[3])]
        arrows += [(asset.id, other, 1.0) for other in users]
    sequence, broken = pattern.order(items, arrows)
    item_by_id = {i[0]: i for i in items}
    ordered_items = [item_by_id[aid] for aid in sequence if aid in item_by_id]
    minutes = {i[0]: i[6] for i in items}

    books = [b for b in db.scalars(select(BookRow).where(BookRow.id.in_(row.book_ids)))]
    prompt_body = _outline_prompt(user, books, ordered_items, arrows)
    try:
        outline = _llm(db, user, hard=True).generate_json(
            load_prompt("lecture_outline"), prompt_body, LectureOutline
        )
    except LLMError as exc:
        raise AppError(
            "AI_UNAVAILABLE",
            "AI timed out or is temporarily busy. Please try again.",
            503,
            {"reason": "error", "detail": str(exc)[:180]},
        ) from exc

    if not custom_title and outline.title and outline.title.strip():
        row.title = outline.title.strip()[:200]

    units = _normalize_outline(outline, sequence, by_id, minutes)
    _save_outline(db, row, units, by_id)
    row.confidence = pattern.confidence(items, arrows, len(extra), 0)
    row.outdated = False
    row.changes = []
    row.built_at = utcnow()
    row.broken = len(broken)  # not stored: for the view right after a build


def _save_outline(
    db: Session,
    row: LectureRow,
    units: list[dict[str, Any]],
    assets: dict[int, AssetRow],
) -> None:
    """Replace units and lessons from the AI outline; preserve untouched done lessons & content."""
    old_units = db.scalars(select(LectureUnitRow).where(LectureUnitRow.lecture_id == row.id)).all()
    old_lessons = {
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

    for u, unit_data in enumerate(units):
        unit_assets = unit_data["asset_ids"]
        unit = LectureUnitRow(
            lecture_id=row.id,
            position=u,
            title=unit_data["title"],
            summary=unit_data.get("summary", ""),
            asset_ids=unit_assets,
            quiz_question_ids=quizzes.get(tuple(unit_assets), []),
        )
        db.add(unit)
        db.flush()
        for n, lesson_data in enumerate(unit_data["lessons"]):
            lesson_assets = lesson_data["asset_ids"]
            key = tuple(lesson_assets)
            before = old_lessons.get(key)
            status = LectureLessonStatus.todo.value
            done_at = None
            content_markdown = None
            ai_supplement_markdown = None
            ai_notes: list[dict] = []
            generated_at = None
            changed = not first_build

            if before is not None:
                done_stale = before.done_at is not None and any(
                    a in assets and _aware(assets[a].updated_at) > _aware(before.done_at)
                    for a in lesson_assets
                )
                gen_stale = before.generated_at is not None and any(
                    a in assets and _aware(assets[a].updated_at) > _aware(before.generated_at)
                    for a in lesson_assets
                )
                changed = done_stale or gen_stale or bool(before.changed)
                if not done_stale:
                    status, done_at = before.status, before.done_at
                if not gen_stale:
                    ai_supplement_markdown = before.ai_supplement_markdown
                    if before.content_markdown:
                        content_markdown = before.content_markdown
                        ai_notes = list(before.ai_notes or [])
                        generated_at = before.generated_at
                if not done_stale and not gen_stale:
                    changed = False

            db.add(
                LectureLessonRow(
                    lecture_id=row.id,
                    unit_id=unit.id,
                    position=n,
                    title=lesson_data["title"],
                    objective=lesson_data.get("objective", ""),
                    asset_ids=lesson_assets,
                    estimated_minutes=lesson_data.get("estimated_minutes", 15),
                    missing_concepts=lesson_data.get("missing_concepts", []),
                    content_markdown=content_markdown,
                    ai_supplement_markdown=ai_supplement_markdown,
                    ai_notes=ai_notes,
                    generated_at=generated_at,
                    status=status,
                    done_at=done_at,
                    changed=changed,
                )
            )


def _aware(moment: datetime) -> datetime:
    from datetime import UTC

    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


def _sync_outdated(db: Session, row: LectureRow) -> bool:
    """Flag a lecture as outdated when its source Books changed since `built_at` (no AI calls).

    Also marks affected lessons with `changed = True` and records human-readable `changes`.
    Returns True if any database field was updated.
    """
    if row.built_at is None:
        return False
    built = _aware(row.built_at)
    all_assets = db.scalars(select(AssetRow).where(AssetRow.book_id.in_(row.book_ids))).all()
    by_id = {a.id: a for a in all_assets}
    lessons = db.scalars(
        select(LectureLessonRow).where(LectureLessonRow.lecture_id == row.id)
    ).all()
    known_ids = {aid for ls in lessons for aid in (ls.asset_ids or [])}

    changes: list[str] = []
    affected_ids: set[int] = set()

    for asset in all_assets:
        if asset.deleted_at is not None:
            if asset.id in known_ids:
                changes.append(f"removed: {asset.title}")
                affected_ids.add(asset.id)
            continue
        if _placeholder(asset):
            continue
        if asset.id not in known_ids:
            if _aware(asset.created_at) > built or _aware(asset.updated_at) > built:
                changes.append(f"new: {asset.title}")
        elif _aware(asset.updated_at) > built:
            changes.append(f"changed: {asset.title}")
            affected_ids.add(asset.id)

    for aid in known_ids:
        if aid not in by_id:
            other = db.get(AssetRow, aid)
            if other is None or other.deleted_at is not None:
                changes.append(f"removed: {other.title if other else f'#{aid}'}")
                affected_ids.add(aid)
            elif _aware(other.updated_at) > built:
                changes.append(f"changed: {other.title}")
                affected_ids.add(aid)

    if not changes:
        return False

    dirty = False
    trimmed = changes[:20]
    if not row.outdated or list(row.changes or []) != trimmed:
        row.outdated = True
        row.changes = trimmed
        dirty = True
    for lesson in lessons:
        if affected_ids & set(lesson.asset_ids or []) and not lesson.changed:
            lesson.changed = True
            dirty = True
    return dirty


@jobs.register("lecture.rebuild", every=REBUILD_EVERY)
def rebuild_changed(db: Session, user: UserRow, now: datetime) -> None:
    """Flag lectures whose source Books changed since they were built (never calls AI in background;
    the student clicks the single Update button when ready)."""
    rows = db.scalars(select(LectureRow).where(LectureRow.user_id == user.id)).all()
    dirty = False
    for row in rows:
        if _sync_outdated(db, row):
            dirty = True
    if dirty:
        db.commit()


def _follow(db: Session, user: UserRow, row: LectureRow) -> None:
    """The plan follows a scheduled lecture (seam S10)."""
    from src.planner.service import replan

    if row.schedule:
        replan(db, user, PlanReason.book_changed)


# --- Step 2: Lazy Lesson Content & Highlight-to-Explain ----------------------------------------


def generate_lesson(
    db: Session,
    user: UserRow,
    lesson_id: int,
    *,
    force: bool = False,
    mode: str = "rewrite",
) -> LectureLesson:
    """Author rich Markdown lecture content (`rewrite`) or an AI supplement (`supplement`)."""
    from src.books.assets import (
        asset_for_ai,
        asset_format,
        ensure_image_read,
        is_ai_content_asset,
    )
    from src.progress.mastery import weak_topics

    lesson = db.get(LectureLessonRow, lesson_id)
    if lesson is None:
        raise AppError("NOT_FOUND", "Lesson not found", 404)
    lecture = (
        _owned(db, user, lesson.lecture_id) if force else _visible(db, user, lesson.lecture_id)
    )

    is_supplement = mode == "supplement"
    existing = lesson.ai_supplement_markdown if is_supplement else lesson.content_markdown
    if existing and not force and not lesson.changed:
        return LectureLesson.model_validate(lesson)

    _require_ai(user, "generate lesson content")
    unit = db.get(LectureUnitRow, lesson.unit_id)
    ids = list(lesson.asset_ids or [])
    by_id = (
        {
            a.id: a
            for a in db.scalars(
                select(AssetRow).where(AssetRow.id.in_(ids), AssetRow.deleted_at.is_(None))
            )
        }
        if ids
        else {}
    )
    assets = [by_id[aid] for aid in ids if aid in by_id]
    weak_ids = {t.asset_id for t in weak_topics(db, user)}

    header = [
        f"Lecture: {lecture.title}",
        f"Unit: {unit.title if unit else lecture.title}",
    ]
    if unit and unit.summary:
        header.append(f"Unit summary: {unit.summary}")
    header.append(f"Lesson: {lesson.title}")
    if lesson.objective:
        header.append(f"Objective: {lesson.objective}")
    if lesson.missing_concepts:
        missing_str = ", ".join(lesson.missing_concepts)
        header.append(f"Missing foundational concepts to explain briefly: {missing_str}")
    header.append(f"Student level: {getattr(user, 'learner_level', None) or 'university'}")
    header.append(f"Student language: {user.language or 'en'}")
    weak_here = [a.title for a in assets if a.id in weak_ids]
    if weak_here:
        header.append("Student weak topics in this lesson: " + ", ".join(weak_here))

    sources: list[str] = []
    budget = LESSON_TOTAL_CHARS
    for a in assets:
        a = ensure_image_read(db, user, a)
        if not is_ai_content_asset(a, db=db):
            continue
        fmt = asset_format(a)
        body = asset_for_ai(a, db=db)[: min(LESSON_ASSET_CHARS, max(400, budget))]
        if not body.strip():
            body = a.title
        sources.append(source_tag(body, id=a.id, file=a.title, page=1, type=fmt))
        budget -= len(body)
        if budget <= 0:
            break

    if not sources:
        raise AppError(
            "NOT_ENOUGH_CONTENT",
            "This lesson only has reference links/videos or unread files; "
            "add study notes before generating with AI.",
            422,
        )

    prompt_name = "lecture_supplement" if is_supplement else "lecture_lesson"
    prompt_body = "\n".join(header) + "\n\n" + "\n\n".join(sources)
    try:
        raw = _llm(db, user, hard=True).generate_text(load_prompt(prompt_name), prompt_body)
    except LLMError as exc:
        raise AppError(
            "AI_UNAVAILABLE",
            "AI timed out or is temporarily busy while writing this lesson. Please try again.",
            503,
            {"reason": "error", "detail": str(exc)[:180]},
        ) from exc

    text = _strip_fence(raw)[:40_000]
    if not text:
        raise AppError("AI_UNAVAILABLE", "AI returned an empty lesson. Please try again.", 503)

    if is_supplement:
        lesson.ai_supplement_markdown = text
        lesson.changed = False
    else:
        lesson.content_markdown = text
        lesson.generated_at = utcnow()
        lesson.changed = False
        if force:
            lesson.ai_notes = []
    db.commit()
    return LectureLesson.model_validate(lesson)


def reset_lesson_ai(
    db: Session, user: UserRow, lesson_id: int, part: str = "rewrite"
) -> LectureLesson:
    """Clear AI-generated rewrite and/or supplement so the lesson falls back to its Book."""
    lesson = db.get(LectureLessonRow, lesson_id)
    if lesson is None:
        raise AppError("NOT_FOUND", "Lesson not found", 404)
    _owned(db, user, lesson.lecture_id)
    if part in ("rewrite", "all"):
        lesson.content_markdown = None
        lesson.generated_at = None
        lesson.ai_notes = []
    if part in ("supplement", "all"):
        lesson.ai_supplement_markdown = None
    db.commit()
    return LectureLesson.model_validate(lesson)


def explain_lesson(
    db: Session, user: UserRow, lesson_id: int, selection: str, question: str = ""
) -> LectureLesson:
    """Highlight-to-explain directly on a lesson's AI-written content (or its source assets).
    Saves the explanation into `lesson.ai_notes`. Commits."""
    from src.books.assets import asset_text

    lesson = db.get(LectureLessonRow, lesson_id)
    if lesson is None:
        raise AppError("NOT_FOUND", "Lesson not found", 404)
    _visible(db, user, lesson.lecture_id)
    _require_ai(user, "explain this passage")

    parts: list[str] = []
    if lesson.content_markdown and lesson.content_markdown.strip():
        parts.append(lesson.content_markdown)
    else:
        ids = list(lesson.asset_ids or [])
        rows = (
            db.scalars(
                select(AssetRow).where(AssetRow.id.in_(ids), AssetRow.deleted_at.is_(None))
            ).all()
            if ids
            else []
        )
        parts.extend(asset_text(a) for a in rows if asset_text(a).strip())
    if lesson.ai_supplement_markdown and lesson.ai_supplement_markdown.strip():
        parts.append(lesson.ai_supplement_markdown)
    corpus = "\n\n".join(parts)

    needle = _plain_fold(selection)
    haystack = _plain_fold(corpus)
    if not needle or needle not in haystack:
        raise AppError("VALIDATION_ERROR", "Select text that is in this lesson", 422)

    try:
        text = _llm(db, user).generate_text(
            load_prompt("explain_spot"),
            f"{source_tag(corpus[:GAP_PROMPT_CHARS], file=lesson.title)}\n\n"
            f"Spot: {selection}\nQuestion: {question or 'Explain this simply.'}",
        )
    except LLMError as exc:
        raise AppError(
            "AI_UNAVAILABLE",
            "AI timed out or is temporarily busy. Please try again.",
            503,
            {"reason": "error", "detail": str(exc)[:180]},
        ) from exc

    notes = list(lesson.ai_notes or [])
    notes.append(
        {
            "id": f"lexplain-{len(notes) + 1}-{int(utcnow().timestamp())}",
            "text": text.strip()[:20_000] or "…",
            "highlight": selection.strip()[:2000],
            "question": question.strip()[:500],
            "created_at": utcnow().isoformat(),
            "accepted": False,
        }
    )
    lesson.ai_notes = notes
    db.commit()
    return LectureLesson.model_validate(lesson)


def delete_lesson_note(db: Session, user: UserRow, lesson_id: int, note_id: str) -> LectureLesson:
    """Remove one saved AI highlight note from a lesson. Commits."""
    lesson = db.get(LectureLessonRow, lesson_id)
    if lesson is None:
        raise AppError("NOT_FOUND", "Lesson not found", 404)
    _visible(db, user, lesson.lecture_id)
    lesson.ai_notes = [n for n in (lesson.ai_notes or []) if n.get("id") != note_id]
    db.commit()
    return LectureLesson.model_validate(lesson)


def move_lesson_asset(
    db: Session, user: UserRow, lesson_id: int, body: LessonAssetMove
) -> LectureView:
    """Move one Book card (`asset_id`) from `lesson_id` to `target_lesson_id`. Commits."""
    src_lesson = db.get(LectureLessonRow, lesson_id)
    if src_lesson is None:
        raise AppError("NOT_FOUND", "Source lesson not found", 404)
    row = _owned(db, user, src_lesson.lecture_id)
    dst_lesson = db.get(LectureLessonRow, body.target_lesson_id)
    if dst_lesson is None or dst_lesson.lecture_id != row.id:
        raise AppError("NOT_FOUND", "Target lesson not found", 404)

    src_ids = list(src_lesson.asset_ids or [])
    if body.asset_id not in src_ids:
        raise AppError("NOT_FOUND", "Card not found in source lesson", 404)
    if src_lesson.id == dst_lesson.id:
        return view(db, user, row.id)

    src_ids = [aid for aid in src_ids if aid != body.asset_id]
    dst_ids = [aid for aid in (dst_lesson.asset_ids or []) if aid != body.asset_id]
    pos = (
        max(0, min(len(dst_ids), int(body.position)))
        if body.position is not None
        else len(dst_ids)
    )
    dst_ids.insert(pos, body.asset_id)

    src_lesson.asset_ids = src_ids
    dst_lesson.asset_ids = dst_ids
    asset_map = {
        a.id: a
        for a in db.scalars(
            select(AssetRow).where(AssetRow.id.in_([*src_ids, *dst_ids]))
        ).all()
    }
    if src_ids:
        src_lesson.estimated_minutes = max(
            5, min(180, round(sum(_minutes(asset_map[aid]) for aid in src_ids if aid in asset_map)))
        )
    dst_lesson.estimated_minutes = max(
        5, min(180, round(sum(_minutes(asset_map[aid]) for aid in dst_ids if aid in asset_map)))
    )

    src_unit = db.get(LectureUnitRow, src_lesson.unit_id)
    dst_unit = db.get(LectureUnitRow, dst_lesson.unit_id)
    if (
        not src_ids
        and not (src_lesson.content_markdown and src_lesson.content_markdown.strip())
        and not (src_lesson.ai_supplement_markdown and src_lesson.ai_supplement_markdown.strip())
    ):
        db.delete(src_lesson)
    db.flush()
    if src_unit is not None:
        _sync_unit_assets(db, src_unit)
    if dst_unit is not None and (src_unit is None or dst_unit.id != src_unit.id):
        _sync_unit_assets(db, dst_unit)
    db.commit()
    return view(db, user, row.id)


# --- Reading and studying ----------------------------------------------------------------------


def view(db: Session, user: UserRow, lecture_id: int) -> LectureView:
    """A lecture with its units, lessons, outdated status and missing concepts."""
    row = _visible(db, user, lecture_id)
    if _sync_outdated(db, row):
        db.commit()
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
    assets = (
        {a.id: a for a in db.scalars(select(AssetRow).where(AssetRow.id.in_(ids)))} if ids else {}
    )
    shown = []
    gaps: list[str] = []
    seen_gaps: set[str] = set()
    for unit in units:
        mine = [LectureLesson.model_validate(x) for x in lessons if x.unit_id == unit.id]
        for ls in mine:
            for concept in ls.missing_concepts:
                low = concept.lower()
                if low not in seen_gaps:
                    seen_gaps.add(low)
                    gaps.append(concept)
        formats = [assets[a].format for a in unit.asset_ids if a in assets]
        shown.append(
            LectureUnitView(
                unit=LectureUnit.model_validate(unit),
                lessons=mine,
                done=bool(mine) and all(x.status == LectureLessonStatus.done for x in mine),
                needs_practice=not pattern.PRACTICE & set(formats),
            )
        )
    return LectureView(
        lecture=Lecture.model_validate(row),
        units=shown,
        gaps=gaps,
        written_asset_ids=[],
        broken_arrows=getattr(row, "broken", 0),
    )


def list_lectures(db: Session, user: UserRow, book_id: int | None = None) -> list[LectureRow]:
    """The student's lectures, newest first; `book_id` = the lectures that use that Book."""
    rows = db.scalars(select(LectureRow).order_by(LectureRow.id.desc())).all()
    mine = []
    dirty = False
    for row in rows:
        if row.user_id != user.id:
            if row.scope != "shared":
                continue
            try:
                _visible(db, user, row.id)
            except AppError:
                continue
        if book_id is None or book_id in row.book_ids:
            if _sync_outdated(db, row):
                dirty = True
            mine.append(row)
    if dirty:
        db.commit()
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


def create_unit(
    db: Session, user: UserRow, lecture_id: int, body: LectureUnitCreate
) -> LectureView:
    """Create a manual unit/group on a lecture without calling AI. Commits."""
    row = _owned(db, user, lecture_id)
    units = db.scalars(
        select(LectureUnitRow)
        .where(LectureUnitRow.lecture_id == row.id)
        .order_by(LectureUnitRow.position, LectureUnitRow.id)
    ).all()
    next_pos = (units[-1].position + 1) if units else 0
    db.add(
        LectureUnitRow(
            lecture_id=row.id,
            position=next_pos,
            title=body.title.strip()[:200],
            summary=body.summary.strip()[:500],
            asset_ids=[],
            quiz_question_ids=[],
        )
    )
    db.commit()
    return view(db, user, row.id)


def update_unit(
    db: Session, user: UserRow, unit_id: int, body: LectureUnitUpdate
) -> LectureView:
    """Rename or reorder a unit/group on a lecture. Commits."""
    unit = db.get(LectureUnitRow, unit_id)
    if unit is None:
        raise AppError("NOT_FOUND", "Unit not found", 404)
    row = _owned(db, user, unit.lecture_id)
    changes = body.model_dump(exclude_unset=True)
    if "title" in changes:
        unit.title = changes["title"].strip()[:200]
    if "summary" in changes:
        unit.summary = changes["summary"].strip()[:500]
    if "position" in changes:
        units = [
            u
            for u in db.scalars(
                select(LectureUnitRow)
                .where(LectureUnitRow.lecture_id == row.id)
                .order_by(LectureUnitRow.position, LectureUnitRow.id)
            ).all()
            if u.id != unit.id
        ]
        target_pos = max(0, min(len(units), int(changes["position"])))
        units.insert(target_pos, unit)
        for idx, u in enumerate(units):
            u.position = idx
        db.commit()
        _follow(db, user, row)
        return view(db, user, row.id)
    db.commit()
    return view(db, user, row.id)


def delete_unit(db: Session, user: UserRow, unit_id: int) -> LectureView:
    """Delete a unit/group, moving its lessons to the first remaining group. Commits."""
    unit = db.get(LectureUnitRow, unit_id)
    if unit is None:
        raise AppError("NOT_FOUND", "Unit not found", 404)
    row = _owned(db, user, unit.lecture_id)
    units = list(
        db.scalars(
            select(LectureUnitRow)
            .where(LectureUnitRow.lecture_id == row.id)
            .order_by(LectureUnitRow.position, LectureUnitRow.id)
        ).all()
    )
    if len(units) <= 1:
        raise AppError("VALIDATION_ERROR", "Keep at least one group in the lecture", 422)
    remaining = [u for u in units if u.id != unit.id]
    target = remaining[0]
    moving = db.scalars(
        select(LectureLessonRow)
        .where(LectureLessonRow.unit_id == unit.id)
        .order_by(LectureLessonRow.position, LectureLessonRow.id)
    ).all()
    existing_target = db.scalars(
        select(LectureLessonRow)
        .where(LectureLessonRow.unit_id == target.id)
        .order_by(LectureLessonRow.position, LectureLessonRow.id)
    ).all()
    next_pos = len(existing_target)
    for ls in moving:
        ls.unit_id = target.id
        ls.position = next_pos
        next_pos += 1
    db.flush()
    _sync_unit_assets(db, target)
    db.delete(unit)
    for idx, u in enumerate(remaining):
        u.position = idx
    db.commit()
    _follow(db, user, row)
    return view(db, user, row.id)


def update_lesson(
    db: Session, user: UserRow, lesson_id: int, body: LessonUpdate
) -> LectureLesson:
    """Update a lesson's done status, title, group (`unit_id`), or order (`position`). Commits."""
    lesson = db.get(LectureLessonRow, lesson_id)
    if lesson is None:
        raise AppError("NOT_FOUND", "Lesson not found", 404)
    row = _owned(db, user, lesson.lecture_id)
    changes = body.model_dump(exclude_unset=True)

    reordered = False
    if "title" in changes:
        lesson.title = changes["title"].strip()[:200]
    if "asset_ids" in changes and changes["asset_ids"] is not None:
        raw_ids = list(dict.fromkeys(int(aid) for aid in changes["asset_ids"]))
        valid_rows = {
            a.id: a
            for a in db.scalars(
                select(AssetRow).where(
                    AssetRow.id.in_(raw_ids),
                    AssetRow.book_id.in_(row.book_ids),
                    AssetRow.deleted_at.is_(None),
                )
            ).all()
        }
        if len(valid_rows) != len(raw_ids):
            raise AppError("NOT_FOUND", "Asset not found in this lecture's Books", 404)
        lesson.asset_ids = raw_ids
        if raw_ids:
            lesson.estimated_minutes = max(
                5, min(180, round(sum(_minutes(valid_rows[aid]) for aid in raw_ids)))
            )
        cur_unit = db.get(LectureUnitRow, lesson.unit_id)
        if cur_unit is not None:
            _sync_unit_assets(db, cur_unit)
    if "unit_id" in changes or "position" in changes:
        old_unit = db.get(LectureUnitRow, lesson.unit_id)
        target_unit_id = changes.get("unit_id", lesson.unit_id)
        target_unit = db.get(LectureUnitRow, target_unit_id)
        if target_unit is None or target_unit.lecture_id != row.id:
            raise AppError("NOT_FOUND", "Target group not found", 404)

        siblings = [
            ls
            for ls in db.scalars(
                select(LectureLessonRow)
                .where(LectureLessonRow.unit_id == target_unit.id)
                .order_by(LectureLessonRow.position, LectureLessonRow.id)
            ).all()
            if ls.id != lesson.id
        ]
        pos = (
            max(0, min(len(siblings), int(changes["position"])))
            if "position" in changes
            else len(siblings)
        )
        lesson.unit_id = target_unit.id
        siblings.insert(pos, lesson)
        for idx, ls in enumerate(siblings):
            ls.position = idx
        db.flush()
        _sync_unit_assets(db, target_unit)
        if old_unit is not None and old_unit.id != target_unit.id:
            _sync_unit_assets(db, old_unit)
        reordered = True

    if "status" in changes:
        db.commit()
        return mark_lesson(db, user, lesson_id, changes["status"])

    db.commit()
    if reordered:
        _follow(db, user, row)
    return LectureLesson.model_validate(lesson)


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
    if not unit.asset_ids:
        raise AppError(
            "NOT_ENOUGH_CONTENT",
            "Add at least one lesson with notes to this group first",
            422,
        )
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
    return [QuestionType.multiple_choice, QuestionType.true_false]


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


# --- Guided solving and asset-level "explain this spot" ----------------------------------------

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
            text = _llm(db, user).generate_text(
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
    from src.books.assets import asset_for_ai, asset_format, asset_text, get_asset_for

    asset = get_asset_for(db, user, asset_id)
    if _plain_fold(selection) not in _plain_fold(asset_text(asset)):
        raise AppError("VALIDATION_ERROR", "Select text that is in this asset", 422)
    _require_ai(user, "explain this passage")
    try:
        ai_src = source_tag(
            asset_for_ai(asset, db=db)[:GAP_PROMPT_CHARS],
            file=asset.title,
            type=asset_format(asset),
        )
        text = _llm(db, user).generate_text(
            load_prompt("explain_spot"),
            f"{ai_src}\n\n"
            f"Spot: {selection}\nQuestion: {question or 'Explain this simply.'}",
        )
    except LLMError as exc:
        raise AppError(
            "AI_UNAVAILABLE",
            "AI timed out or is temporarily busy. Please try again.",
            503,
            {"reason": "error", "detail": str(exc)[:180]},
        ) from exc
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
