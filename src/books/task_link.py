"""Which Book or assets a task is about, and its effort (A06, v2 WP12).

`decide` is pure: explicit mentions (Book names, asset titles, "chương 3"), word overlap with the
assets' text, a margin over the second best. The database part links a task when it is saved,
retries unlinked tasks when a Book of their Course changes and in a lazy job, and asks AI about
one unsure task at a time through the referee (A17). A link the student made is never changed.
Spec: docs/v2/04 Algorithms/A06 Task understanding.md.
"""

import math
import re
from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, load_prompt
from src.core import jobs
from src.models.schemas import PlanReason, TaskLinkPick, TaskLinkStatus, TaskStatus, TaskType
from src.models.tables import AssetRow, BookRow, RefereeLogRow, TaskRow, UserRow
from src.planner import quick_add
from src.referee import review
from src.referee.service import input_hash
from src.retrieval.search import STOPWORDS, _fold

W_EXPLICIT, W_TEXT, W_COURSE = 0.5, 0.35, 0.15
LINK_MIN = 0.45  # minimum score to link
MARGIN = 0.1  # the best must beat the second best by this
CHAPTER_MATCH = 0.8  # "chương 3" names the asset of chapter 3 a little less surely than its title
MIN_TITLE = 4  # shorter titles ("Lab") are too common to count as a mention
MAX_ASSETS = 300  # newest assets of the Course looked at
MAX_TEXT = 4000  # characters of an asset compared
RETRY_EVERY = timedelta(hours=6)
AI_ASSETS = 40  # asset titles shown to AI per Book
_WORD = re.compile(r"\w+")
_NUMBER = r"(\d{1,3})(?!\d)"
_CHAPTER = re.compile(
    r"(?<!\w)(?:chuong|chapter|chap|ch\.?|bai|lesson|section|unit|phan|part|tuan|week|tiet)\s*"
    + _NUMBER
)
_LEADING_NUMBER = re.compile(r"^\s*" + _NUMBER + r"\s*[.):\-–]")

# A candidate is (id, book_id, title, text); a Book is (id, title).
Book = tuple[int, str]
Candidate = tuple[int, int, str, str]


def _words(text: str) -> Counter[str]:
    return Counter(
        w
        for w in _WORD.findall(_fold(text))
        if len(w) > 1 and w not in STOPWORDS and not w.isdigit()
    )


def cosine(a: Counter[str], b: Counter[str]) -> float:
    """Cosine of two word counts (0 when one is empty)."""
    if not a or not b:
        return 0.0
    dot = sum(count * b[word] for word, count in a.items())
    return dot / (
        math.sqrt(sum(v * v for v in a.values())) * math.sqrt(sum(v * v for v in b.values()))
    )


def chapters(text: str) -> set[int]:
    """Chapter, lesson or section numbers named in a text ("chương 3", "Bài 5", "3. Sorting")."""
    folded = _fold(text)
    found = {int(m[1]) for m in _CHAPTER.finditer(folded)}
    if m := _LEADING_NUMBER.match(folded):
        found.add(int(m[1]))
    return found


def _mentions(title: str, folded_task: str) -> bool:
    name = " ".join(_fold(title).split())
    return (
        len(name) >= MIN_TITLE
        and re.search(rf"(?<!\w){re.escape(name)}(?!\w)", folded_task) is not None
    )


def decide(
    text: str, books: list[Book], assets: list[Candidate]
) -> tuple[int | None, list[int], float]:
    """Pick the Book (and the assets it names) a task text is about: (book_id, asset_ids,
    confidence). No link when the best score is under LINK_MIN or less than MARGIN ahead of the
    second best Book (A06 steps 1–4)."""
    folded = " ".join(_fold(text).split())
    words, numbers = _words(text), chapters(text)
    if not books or (not words and not numbers):
        return None, [], 0.0
    book_words: dict[int, Counter[str]] = {book_id: Counter() for book_id, _ in books}
    named: dict[int, list[int]] = {book_id: [] for book_id, _ in books}
    scores: dict[int, float] = {}
    for asset_id, book_id, title, body in assets:
        if book_id not in book_words:
            continue
        own = _words(f"{title} {body}")
        book_words[book_id].update(own)
        explicit = 0.0
        if _mentions(title, folded):
            explicit = 1.0
        elif numbers & chapters(title):
            explicit = CHAPTER_MATCH
        if explicit:
            named[book_id].append(asset_id)
        score = W_EXPLICIT * explicit + W_TEXT * cosine(words, own) + W_COURSE
        scores[book_id] = max(scores.get(book_id, 0.0), score)
    for book_id, title in books:
        explicit = 1.0 if _mentions(title, folded) else 0.0
        whole = W_EXPLICIT * explicit + W_TEXT * cosine(words, book_words[book_id]) + W_COURSE
        scores[book_id] = max(scores.get(book_id, 0.0), whole)
    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    best_id, best = ranked[0]
    second = ranked[1][1] if len(ranked) > 1 else 0.0
    gap = best - second
    confidence = round(best * min(1.0, gap / MARGIN), 3)
    if best < LINK_MIN or gap < MARGIN:
        return None, [], confidence
    return best_id, sorted(named[best_id]), confidence


def effort_hours(text: str, minutes: list[float], task_type: TaskType) -> float:
    """Hours of a task the student left empty: written in the text, else the linked assets'
    minutes (A01), else the default of its type (A06 step 5)."""
    from src.planner.scheduler import default_hours  # the planner imports the books

    written = quick_add._find_hours(text.lower())
    if written is not None:
        return written
    total = sum(minutes) / 60
    if total > 0:
        return round(min(100.0, max(0.5, total)), 2)
    return default_hours(task_type)


# --- The database ------------------------------------------------------------------------------


def _candidates(db: Session, user: UserRow, course_id: int) -> tuple[list[Book], list[Candidate]]:
    from src.books.assets import asset_text  # assets import the planner, which imports this

    books = db.scalars(
        select(BookRow).where(
            BookRow.user_id == user.id,
            BookRow.course_id == course_id,
            BookRow.deleted_at.is_(None),
        )
    ).all()
    ids = [book.id for book in books]
    rows = db.scalars(
        select(AssetRow)
        .where(AssetRow.book_id.in_(ids), AssetRow.deleted_at.is_(None))
        .order_by(AssetRow.id.desc())
        .limit(MAX_ASSETS)
    ).all()
    return (
        [(book.id, book.name) for book in books],
        [(row.id, row.book_id, row.title, asset_text(row)[:MAX_TEXT]) for row in rows],
    )


def _minutes(db: Session, book_id: int, asset_ids: list[int]) -> list[float]:
    query = select(AssetRow.measure).where(
        AssetRow.book_id == book_id, AssetRow.deleted_at.is_(None), AssetRow.done.is_(False)
    )
    if asset_ids:
        query = query.where(AssetRow.id.in_(asset_ids))
    return [float((m or {}).get("completion_minutes") or 0) for m in db.scalars(query)]


def guessed_hours(task: TaskRow) -> bool:
    """True while the task still has the default hours of its type: nobody wrote them."""
    from src.planner.scheduler import default_hours

    return task.est_hours == default_hours(TaskType(task.type))


def _apply(
    db: Session,
    task: TaskRow,
    book_id: int | None,
    asset_ids: list[int],
    confidence: float,
    guessed: bool,
) -> bool:
    """Store a link the algorithm (or AI) found; True when the planner must look again."""
    before = task.book_id, list(task.asset_ids or []), task.est_hours
    task.book_id, task.asset_ids = book_id, asset_ids
    task.link_status = (TaskLinkStatus.auto if book_id else TaskLinkStatus.unlinked).value
    task.link_confidence = confidence
    if guessed:
        minutes = _minutes(db, book_id, asset_ids) if book_id else []
        task.est_hours = effort_hours(
            f"{task.title} {task.description}", minutes, TaskType(task.type)
        )
    return (task.book_id, list(task.asset_ids or []), task.est_hours) != before


def link(db: Session, user: UserRow, task: TaskRow, guessed: bool | None = None) -> bool:
    """Link a task to the Book it is about (A06). A link made by the student stays. `guessed` =
    the student left the hours empty (default: the task still has its type's default hours).
    Returns True when the link or the hours changed. Does not commit."""
    if task.link_status == TaskLinkStatus.user.value:
        return False
    books, assets = _candidates(db, user, task.course_id)
    book_id, asset_ids, confidence = decide(f"{task.title}\n{task.description}", books, assets)
    return _apply(
        db,
        task,
        book_id,
        asset_ids,
        confidence,
        guessed_hours(task) if guessed is None else guessed,
    )


def _waiting(db: Session, user: UserRow, course_id: int | None = None) -> list[TaskRow]:
    query = select(TaskRow).where(
        TaskRow.user_id == user.id,
        TaskRow.status != TaskStatus.done.value,
        or_(TaskRow.link_status.is_(None), TaskRow.link_status == TaskLinkStatus.unlinked.value),
    )
    if course_id is not None:
        query = query.where(TaskRow.course_id == course_id)
    return list(db.scalars(query.order_by(TaskRow.id)))


def retry(db: Session, user: UserRow, course_id: int | None = None) -> bool:
    """Try the unlinked open tasks of a Course again (all Courses with None), e.g. after a Book
    or asset changed (A06 step 6). Returns True when one got linked. Does not commit."""
    changed = False
    for task in _waiting(db, user, course_id):
        changed = link(db, user, task) or changed
    return changed


@jobs.register("a06_retry", every=RETRY_EVERY)
def retry_job(db: Session, user: UserRow, now: datetime) -> None:
    """The nightly retry of unlinked tasks, then AI's view of one unsure task (A06, A17)."""
    from src.planner.service import replan  # the planner imports the books

    changed = retry(db, user)
    changed = ai_check(db, user) or changed
    db.commit()
    if changed:
        replan(db, user, PlanReason.task_changed)


def ai_check(db: Session, user: UserRow) -> bool:
    """Ask AI about the least sure task that was not asked about yet; the referee keeps AI's pick
    only when it names a Book (and assets) of the task's Course (A17). Does not commit."""
    asked = set(
        db.scalars(
            select(RefereeLogRow.input_hash).where(
                RefereeLogRow.user_id == user.id, RefereeLogRow.algorithm == "A06"
            )
        )
    )
    query = select(TaskRow).where(
        TaskRow.user_id == user.id,
        TaskRow.status != TaskStatus.done.value,
        or_(TaskRow.link_status.is_(None), TaskRow.link_status != TaskLinkStatus.user.value),
    )
    for task in sorted(db.scalars(query), key=lambda t: (t.link_confidence or 0, t.id)):
        books, assets = _candidates(db, user, task.course_id)
        if not books:
            continue
        table = {
            "task": f"{task.title}\n{task.description}"[:2000],
            "books": [
                {
                    "id": book_id,
                    "title": title,
                    "assets": [{"id": a[0], "title": a[2]} for a in assets if a[1] == book_id][
                        :AI_ASSETS
                    ],
                }
                for book_id, title in books
            ],
        }
        if input_hash(table) in asked:
            continue
        return _ask(db, user, task, table, books, assets)
    return False


def _ask(
    db: Session,
    user: UserRow,
    task: TaskRow,
    table: dict,
    books: list[Book],
    assets: list[Candidate],
) -> bool:
    of_book = {a[0]: a[1] for a in assets}
    known = {book_id for book_id, _ in books}
    mine = TaskLinkPick(book_id=task.book_id, asset_ids=list(task.asset_ids or []))

    def valid(pick: TaskLinkPick) -> bool:
        if pick.book_id is None:
            return not pick.asset_ids
        return pick.book_id in known and all(of_book.get(a) == pick.book_id for a in pick.asset_ids)

    def ask(client: LLMClient) -> TaskLinkPick:
        return client.generate_json(load_prompt("link_task"), str(table), TaskLinkPick)

    decision = review(
        db,
        user,
        "A06",
        table,
        mine,
        task.link_confidence or 0,
        ask,
        hard_checks=valid,
        metric=lambda pick: 1.0 if valid(pick) and pick.book_id is not None else 0.0,
        same=lambda a, b: a.book_id == b.book_id and set(a.asset_ids) == set(b.asset_ids),
    )
    if not decision.used_ai:
        return False
    pick = decision.result
    return _apply(
        db, task, pick.book_id, sorted(pick.asset_ids), decision.confidence, guessed_hours(task)
    )
