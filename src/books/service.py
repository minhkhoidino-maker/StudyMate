"""Books (v2, ADR 0020): a study place for one subject, made of assets on a whiteboard.

Spec: docs/v2/02 Core objects/Book.md. A Book belongs to a Course; a Book with no fitting Course
goes to the student's "Unsorted" Course. Closed, a Book is a card ("description paper"); a deleted
Book stays in the trash for 30 days. Every route reaches a Book only through `get_book_for`
(seam S2): owner-only now, roles come with sharing (WP17).
"""

from datetime import datetime, timedelta
from typing import Literal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from src.books.files import book_file_paths, unlink_all
from src.core import jobs
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import (
    BookCard,
    BookCreate,
    BookShelfPlacement,
    BookSource,
    BookStatus,
    BookUpdate,
    PlanReason,
    SessionKind,
    ShelfLayout,
    ShelfLayoutUpdate,
    ShelfPosition,
    WorkItem,
    WorkPart,
)
from src.models.tables import (
    AssetRow,
    BookMemberRow,
    BookRow,
    CourseRow,
    MasteryStateRow,
    StarEventRow,
    StudySessionRow,
    TaskRow,
    UserRow,
)
from src.practice import mastery

TRASH_DAYS = 30  # Book note: the trash keeps a deleted Book for 30 days
UNSORTED_CODE = "UNS"
UNSORTED_NAME = {"vi": "Chưa phân loại", "en": "Unsorted"}
SHELF_BAYS = 5
SHELF_SLOTS_PER_BAY = 5
SHELF_SLOTS_PER_WING = SHELF_BAYS * SHELF_SLOTS_PER_BAY
MAX_SHELF_WINGS = 12
Need = Literal["view", "edit", "owner"]
Sort = Literal["deadline", "created", "name"]


# --- Courses -----------------------------------------------------------------------------------


def unsorted_course(db: Session, user: UserRow) -> CourseRow:
    """The student's "Unsorted" Course, created the first time it is needed (BOOK, Book note)."""
    course = db.scalar(
        select(CourseRow).where(CourseRow.user_id == user.id, CourseRow.unsorted.is_(True))
    )
    if course is None:
        course = CourseRow(
            user_id=user.id,
            code=UNSORTED_CODE,
            name=UNSORTED_NAME.get(user.language, UNSORTED_NAME["en"]),
            color="#8A8F98",
            unsorted=True,
        )
        db.add(course)
        db.flush()
    return course


def owned_course(db: Session, user: UserRow, course_id: int | None) -> CourseRow:
    """The student's Course, or the Unsorted Course when `course_id` is None; else 404."""
    if course_id is None:
        return unsorted_course(db, user)
    course = db.get(CourseRow, course_id)
    if course is None or course.user_id != user.id:
        raise AppError("NOT_FOUND", "Course not found", 404)
    return course


# --- Access (seam S2) --------------------------------------------------------------------------


def get_book_for(
    db: Session,
    user: UserRow,
    book_id: int,
    need: Need = "view",
    include_deleted: bool = False,
) -> BookRow:
    """The Book if `user` may `need` it, else 404 — not found and "someone else's" look the
    same (AGENTS.md 5.2). Seam S2 with roles (WP17): view = any member, edit = the owner and
    editors, owner = the owner. A Book in the trash is reachable only with `include_deleted`
    (restore), and only by its owner."""
    from src.books import sharing

    book = db.get(BookRow, book_id)
    if book is None or not sharing.allowed(db, user, book, need):
        raise AppError("NOT_FOUND", "Book not found", 404)
    if book.deleted_at is not None and book.user_id != user.id:
        raise AppError("NOT_FOUND", "Book not found", 404)
    if book.deleted_at is not None and not include_deleted:
        raise AppError("NOT_FOUND", "Book not found", 404)
    return book


# --- Status and the flag -----------------------------------------------------------------------


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and value.tzinfo is None:  # SQLite drops the timezone on some paths
        from datetime import UTC

        return value.replace(tzinfo=UTC)
    return value


def book_stars(db: Session, user_id: int, book_id: int) -> float:
    """Stars one student earned in one Book (A15 events; private to that student)."""
    total = db.scalar(
        select(func.coalesce(func.sum(StarEventRow.amount), 0)).where(
            StarEventRow.user_id == user_id, StarEventRow.book_id == book_id
        )
    )
    return float(total or 0)


def close_flag(db: Session, book: BookRow, status: BookStatus, now: datetime) -> None:
    """The flag (Book note): at done or late, total the owner's stars in the Book. Late never
    takes stars away; it only labels the card."""
    book.status = status.value
    book.finished_at = book.finished_at or now
    book.stars_total = book_stars(db, book.user_id, book.id)


def refresh_status(db: Session, book: BookRow, now: datetime | None = None) -> bool:
    """Deadline passed and not done → late (flag closes); deadline moved later → active again.
    Returns True when something changed (the caller commits)."""
    now = now or utcnow()
    deadline = _aware(book.deadline)
    if book.status == BookStatus.done.value:
        return False
    if deadline is not None and deadline <= now:
        if book.status != BookStatus.late.value:
            close_flag(db, book, BookStatus.late, now)
            return True
        return False
    if book.status == BookStatus.late.value:  # the student moved the deadline: open again
        book.status, book.finished_at = BookStatus.active.value, None
        return True
    return False


# --- CRUD --------------------------------------------------------------------------------------


def create_book(
    db: Session,
    user: UserRow,
    body: BookCreate,
    source: BookSource = BookSource.manual,
    commit: bool = True,
) -> BookRow:
    """Create an empty Book; no Course → the Unsorted Course (BOOK)."""
    course = owned_course(db, user, body.course_id)
    data = body.model_dump(exclude={"course_id"})
    pos = next_free_shelf_position(db, user)
    book = BookRow(
        user_id=user.id,
        course_id=course.id,
        source=source.value,
        board={"positions": {}, "clusters": [], "shelf": pos.model_dump(mode="json")},
        **data,
    )
    db.add(book)
    db.flush()
    refresh_status(db, book)
    if commit:
        db.commit()
    return book


def list_books(
    db: Session,
    user: UserRow,
    course_id: int | None = None,
    status: BookStatus | None = None,
    include_deleted: bool = False,
    include_archived: bool = False,
    sort: Sort = "deadline",
) -> list[BookRow]:
    """The student's Books. Trashed Books only with `include_deleted` (the trash view); Books
    of archived Courses only with `include_archived` (the archive), like their tasks (BOOK)."""
    from src.books.sharing import visible_book_ids

    query = select(BookRow).join(CourseRow, CourseRow.id == BookRow.course_id)
    if include_deleted:  # the trash is the owner's
        query = query.where(BookRow.user_id == user.id)
    else:  # their own Books and the ones shared with them (WP17)
        query = query.where(BookRow.id.in_(visible_book_ids(user)))
    if course_id is not None:
        query = query.where(BookRow.course_id == course_id)
    if include_deleted:
        query = query.where(BookRow.deleted_at.is_not(None))
    else:
        query = query.where(BookRow.deleted_at.is_(None))
    if not include_archived:
        query = query.where(CourseRow.archived.is_(False))
    books = list(db.scalars(query))
    changed = [b for b in books if refresh_status(db, b)]
    if changed:
        db.commit()
    if status is not None:
        books = [b for b in books if b.status == status.value]
    far = datetime.max.replace(tzinfo=_aware(utcnow()).tzinfo)
    keys = {
        "deadline": lambda b: (_aware(b.deadline) or far, _aware(b.created_at), b.id),
        "created": lambda b: (-(_aware(b.created_at).timestamp()), b.id),
        "name": lambda b: (b.name.lower(), b.id),
    }
    return sorted(books, key=keys[sort])


def update_book(db: Session, user: UserRow, book_id: int, body: BookUpdate) -> BookRow:
    """Edit a Book; done and late Books stay editable (Book note). `course_id: null` moves the
    Book to the Unsorted Course."""
    book = get_book_for(db, user, book_id, "edit")
    changes = body.model_dump(exclude_unset=True)
    if "course_id" in changes:
        book.course_id = owned_course(db, user, changes.pop("course_id")).id
    if "board" in changes and changes["board"] is not None:
        dumped = body.board.model_dump(mode="json")
        if dumped.get("shelf") is None and (book.board or {}).get("shelf") is not None:
            dumped["shelf"] = (book.board or {})["shelf"]
        changes["board"] = dumped
    for field, value in changes.items():
        setattr(book, field, value)
    refresh_status(db, book)
    db.commit()
    if {"schedule", "deadline", "course_id"} & body.model_fields_set:
        follow_plan(db, user, book)
    return book


def trash_book(db: Session, user: UserRow, book_id: int) -> None:
    """Move a Book to the trash for 30 days (only the owner may)."""
    from src.planner.service import drop_planned

    book = get_book_for(db, user, book_id, "owner")
    book.deleted_at = utcnow()
    drop_planned(db, StudySessionRow.book_id == book.id)
    db.commit()
    follow_plan(db, user, book)


def restore_book(db: Session, user: UserRow, book_id: int) -> BookRow:
    """Take a Book back out of the trash (idempotent)."""
    book = get_book_for(db, user, book_id, "owner", include_deleted=True)
    book.deleted_at = None
    db.commit()
    follow_plan(db, user, book)
    return book


def mark_done(db: Session, user: UserRow, book_id: int) -> BookRow:
    """The done button: the flag closes and totals the Book's stars (Book note)."""
    book = get_book_for(db, user, book_id, "edit")
    if book.status != BookStatus.done.value:
        book.finished_at = None  # a late Book finished now: its finish time is now
        close_flag(db, book, BookStatus.done, utcnow())
        db.commit()
        follow_plan(db, user, book)
    return book


# --- Work for the planner (seam S5) ------------------------------------------------------------


def schedulable_work(db: Session, user: UserRow) -> list[WorkItem]:
    """Seam S5: the Books and single assets the student chose to schedule, with the minutes of
    their unfinished assets (A01): more for weak topics, less for strong ones (A05, R20, R21, R21b,
    R40).

    Left out: Books that are done, late, in the trash or in an archived Course, and Books with
    nothing left to study. Books of the Unsorted Course are each their own subject (R25)."""
    rows = db.execute(
        select(BookRow, AssetRow, CourseRow.unsorted)
        .join(CourseRow, CourseRow.id == BookRow.course_id)
        .join(AssetRow, AssetRow.book_id == BookRow.id)
        .where(
            BookRow.deleted_at.is_(None),
            BookRow.status != BookStatus.done.value,
            CourseRow.archived.is_(False),
            AssetRow.deleted_at.is_(None),
            or_(
                and_(
                    BookRow.user_id == user.id,
                    or_(BookRow.schedule.is_(True), AssetRow.schedule.is_(True)),
                ),
                BookRow.id.in_(  # a shared Book its member chose to schedule (WP17)
                    select(BookMemberRow.book_id).where(
                        BookMemberRow.user_id == user.id, BookMemberRow.schedule.is_(True)
                    )
                ),
            ),
        )
        .order_by(BookRow.id, AssetRow.created_at, AssetRow.id)
    ).all()
    now = utcnow()
    factors = _strengths(db, user)
    finished: dict[int, float] = {}
    found: dict[int, tuple[BookRow, bool, list[tuple[WorkPart, float]]]] = {}
    for book, asset, unsorted in rows:
        measure = asset.measure or {}
        minutes = float(measure.get("completion_minutes") or 0)
        deadline = _aware(book.deadline)
        if minutes <= 0 or (deadline is not None and deadline <= now):
            continue
        if asset.done:
            finished[book.id] = finished.get(book.id, 0) + minutes
            continue
        minutes *= factors.get(asset.id, 1)
        part = WorkPart(
            asset_id=asset.id, minutes=minutes, complexity=measure.get("complexity") or 0
        )
        found.setdefault(book.id, (book, unsorted, []))[2].append(
            (part, float(measure.get("confidence") or 0))
        )
    items = []
    for book, unsorted, parts in found.values():
        minutes = sum(part.minutes for part, _ in parts)
        items.append(
            WorkItem(
                key=f"book:{book.id}",
                kind=SessionKind.book if book.schedule else SessionKind.asset,
                book_id=book.id,
                subject=f"book:{book.id}" if unsorted else f"course:{book.course_id}",
                title=book.name,
                deadline=_aware(book.deadline),
                minutes=round(minutes),
                parts=[part for part, _ in parts],
                confidence=min(1, sum(part.minutes * sure for part, sure in parts) / minutes),
                since=_aware(book.created_at),
                total=round(minutes + finished.get(book.id, 0)),
            )
        )
    from src.lecture.service import as_work  # the lecture module reads the books

    return as_work(db, user, items)  # a scheduled lecture plans its Books in lecture order


def _strengths(db: Session, user: UserRow) -> dict[int, float]:
    """How much more or less time each topic (asset) needs, from the student's answers (R40)."""
    from src.planner.work import STRONG_FACTOR, WEAK_FACTOR

    states = db.scalars(select(MasteryStateRow).where(MasteryStateRow.user_id == user.id))
    return {
        state.asset_id: WEAK_FACTOR if state.weak else STRONG_FACTOR
        for state in states
        if state.weak or mastery.is_strong(state.p_mastered, state.answers)
    }


def follow_plan(db: Session, user: UserRow, book: BookRow, asset: AssetRow | None = None) -> None:
    """Replan from tomorrow after a change to a Book the plan knows: one that is chosen (or the
    changed `asset` is), or one that already has sessions (R44, R56). Unlinked tasks of its Course
    are tried again first (A06). Call it after the commit."""
    from src.books import task_link  # it reads this module too
    from src.planner.service import replan  # the planner reads this module

    linked = task_link.retry(db, user, book.course_id)  # A06 step 6
    if linked:
        db.commit()
        replan(db, user, PlanReason.task_changed)
    chosen = select(AssetRow.id).where(AssetRow.book_id == book.id, AssetRow.schedule.is_(True))
    planned = select(StudySessionRow.id).where(StudySessionRow.book_id == book.id)
    if (
        book.schedule
        or (asset is not None and asset.schedule)
        or (asset is None and db.scalar(chosen.limit(1)) is not None)
        or db.scalar(planned.limit(1)) is not None
    ):
        replan(db, user, PlanReason.book_changed)


# --- The card ----------------------------------------------------------------------------------


def book_card(db: Session, user: UserRow, book: BookRow) -> BookCard:
    """The closed Book as a "description paper" (Book note, answer sheet #10)."""
    course = db.get(CourseRow, book.course_id)
    assets = list(
        db.scalars(
            select(AssetRow).where(AssetRow.book_id == book.id, AssetRow.deleted_at.is_(None))
        )
    )
    done = sum(1 for a in assets if a.done)
    minutes_left = sum(
        float((a.measure or {}).get("completion_minutes", 0) or 0) for a in assets if not a.done
    )
    linked = db.scalar(select(func.count(TaskRow.id)).where(TaskRow.book_id == book.id)) or 0
    members = (
        db.scalar(select(func.count(BookMemberRow.id)).where(BookMemberRow.book_id == book.id)) or 0
    )
    if book.user_id == user.id:
        scheduled = book.schedule
    else:  # a classmate's own choice (WP17)
        member = db.scalar(
            select(BookMemberRow).where(
                BookMemberRow.book_id == book.id, BookMemberRow.user_id == user.id
            )
        )
        scheduled = bool(member and member.schedule)
    return BookCard(
        book=book,
        course_code=course.code,
        course_name=course.name,
        course_color=course.color,
        assets_count=len(assets),
        assets_done=done,
        percent_studied=round(100 * done / len(assets), 1) if assets else 0,
        minutes_left=round(minutes_left, 1),
        stars=book_stars(db, user.id, book.id),
        linked_tasks=linked,
        scheduled=scheduled,
        members_count=members,
    )


# --- Multi-wing 3D bookshelf placement (Concept 1: Gallery Wings) ------------------------------


def _shelf_of(book: BookRow) -> ShelfPosition | None:
    """Read the persisted ShelfPosition from a Book's board JSON, if valid."""
    raw = (book.board or {}).get("shelf")
    if not isinstance(raw, dict):
        return None
    try:
        return ShelfPosition.model_validate(raw)
    except Exception:
        return None


def _set_shelf(book: BookRow, pos: ShelfPosition) -> None:
    """Write ShelfPosition into a Book's board JSON while keeping whiteboard data intact."""
    board = dict(book.board or {})
    board.setdefault("positions", {})
    board.setdefault("clusters", [])
    board["shelf"] = pos.model_dump(mode="json")
    book.board = board


def _first_free_slot(
    taken: set[tuple[int, int, int]], preferred_deck: int | None = None
) -> ShelfPosition:
    """Pick the first unoccupied (deck, bay, slot), overflowing into new wings beyond 25 books."""
    order = list(range(MAX_SHELF_WINGS))
    if preferred_deck is not None and 0 <= preferred_deck < MAX_SHELF_WINGS:
        order.remove(preferred_deck)
        order.insert(0, preferred_deck)
    for deck in order:
        for bay in range(SHELF_BAYS):
            for slot in range(SHELF_SLOTS_PER_BAY):
                if (deck, bay, slot) not in taken:
                    return ShelfPosition(deck=deck, bay=bay, slot=slot)
    return ShelfPosition(deck=MAX_SHELF_WINGS - 1, bay=SHELF_BAYS - 1, slot=SHELF_SLOTS_PER_BAY - 1)


def next_free_shelf_position(
    db: Session, user: UserRow, preferred_deck: int | None = None
) -> ShelfPosition:
    """Next free 3D bookshelf slot for `user`, expanding to Wing II+ after 25 Books (BOOK)."""
    books = list_books(db, user, sort="created")
    taken: set[tuple[int, int, int]] = set()
    for b in books:
        pos = _shelf_of(b)
        if pos is not None:
            taken.add((pos.deck, pos.bay, pos.slot))
    return _first_free_slot(taken, preferred_deck=preferred_deck)


def get_shelf_layout(db: Session, user: UserRow) -> ShelfLayout:
    """Return every visible Book's (deck, bay, slot) and wing count; backfill missing (BOOK)."""
    books = list_books(db, user, sort="deadline")
    taken: set[tuple[int, int, int]] = set()
    assigned: dict[int, ShelfPosition] = {}
    dirty = False

    # First pass: keep valid non-colliding saved positions
    for b in books:
        pos = _shelf_of(b)
        if pos is not None and (pos.deck, pos.bay, pos.slot) not in taken:
            taken.add((pos.deck, pos.bay, pos.slot))
            assigned[b.id] = pos

    # Second pass: place any legacy or colliding Books into the next open slot (spilling past 25)
    for b in books:
        if b.id in assigned:
            continue
        pos = _first_free_slot(taken)
        taken.add((pos.deck, pos.bay, pos.slot))
        assigned[b.id] = pos
        _set_shelf(b, pos)
        dirty = True

    if dirty:
        db.commit()

    placements = [
        BookShelfPlacement(
            book_id=b.id,
            deck=assigned[b.id].deck,
            bay=assigned[b.id].bay,
            slot=assigned[b.id].slot,
        )
        for b in books
    ]
    max_deck = max((p.deck for p in placements), default=0)
    return ShelfLayout(
        wing_count=max(1, max_deck + 1),
        slots_per_wing=SHELF_SLOTS_PER_WING,
        placements=placements,
    )


def update_shelf_layout(db: Session, user: UserRow, body: ShelfLayoutUpdate) -> ShelfLayout:
    """Persist moves or swaps across bays and Gallery Wings atomically (BOOK)."""
    seen_books: set[int] = set()
    seen_coords: set[tuple[int, int, int]] = set()
    updates: list[tuple[BookRow, ShelfPosition]] = []
    for item in body.placements:
        if item.book_id in seen_books:
            raise AppError(
                "VALIDATION_ERROR", f"Duplicate book_id {item.book_id} in placements", 422
            )
        coord = (item.deck, item.bay, item.slot)
        if coord in seen_coords:
            raise AppError("VALIDATION_ERROR", "Two Books cannot share the same shelf slot", 422)
        seen_books.add(item.book_id)
        seen_coords.add(coord)
        book = get_book_for(db, user, item.book_id, "edit")
        updates.append((book, ShelfPosition(deck=item.deck, bay=item.bay, slot=item.slot)))

    # If a moved Book lands on a slot held by an unmentioned Book, swap or relocate the occupant
    all_books = list_books(db, user, sort="deadline")
    occupant_by_coord: dict[tuple[int, int, int], BookRow] = {}
    for b in all_books:
        if b.id in seen_books:
            continue
        pos = _shelf_of(b)
        if pos is not None:
            occupant_by_coord[(pos.deck, pos.bay, pos.slot)] = b

    freed_coords: list[ShelfPosition] = []
    for book, _ in updates:
        old = _shelf_of(book)
        if old is not None and (old.deck, old.bay, old.slot) not in seen_coords:
            freed_coords.append(old)

    displaced: list[BookRow] = []
    for book, target in updates:
        occ = occupant_by_coord.pop((target.deck, target.bay, target.slot), None)
        if occ is not None:
            displaced.append(occ)
        _set_shelf(book, target)

    if displaced:
        taken = set(seen_coords) | set(occupant_by_coord.keys())
        for occ in displaced:
            new_pos = next(
                (c for c in freed_coords if (c.deck, c.bay, c.slot) not in taken),
                None,
            ) or _first_free_slot(taken)
            taken.add((new_pos.deck, new_pos.bay, new_pos.slot))
            _set_shelf(occ, new_pos)

    db.commit()
    return get_shelf_layout(db, user)


# --- Lazy job: empty the trash -----------------------------------------------------------------


@jobs.register("books.purge_trash", every=timedelta(hours=6))
def purge_trash(db: Session, user: UserRow, now: datetime) -> None:
    """Delete for good the student's Books that sat in the trash for 30 days, with their assets
    and original files (cascade). Stars stay: they are effort and are never taken back (Star
    note)."""
    cutoff = now - timedelta(days=TRASH_DAYS)
    old = db.scalars(
        select(BookRow).where(
            BookRow.user_id == user.id,
            BookRow.deleted_at.is_not(None),
            BookRow.deleted_at <= cutoff,
        )
    ).all()
    paths = [path for book in old for path in book_file_paths(db, book.id)]
    for book in old:
        db.delete(book)
    if old:
        db.commit()
        unlink_all(paths)
