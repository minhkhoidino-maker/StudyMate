"""What the planner plans and what a replan moved (A05 part 1). Pure functions only.

A *work item* is an open task or a Book the student chose to schedule. Spec: docs/planner.md and
docs/v2/04 Algorithms/A05 Scheduling.md, rules R20-R25 and R44.
"""

from datetime import date, time, tzinfo

from src.models.schemas import (
    BrokenRule,
    DeadlineTarget,
    PlanChange,
    PlanRule,
    SessionKind,
    SessionStatus,
    StudySession,
    Task,
    TaskStatus,
    TaskType,
    WorkItem,
    WorkPart,
)

GRID_MIN = 15  # every start and end is on a 15-minute grid (R9)
MIN_SESSION_MIN = 30  # the shortest session (R10)
DEFAULT_HOURS = {  # hours of a task created without est_hours (SCH-02, R24)
    TaskType.assignment: 6.0,
    TaskType.lab: 4.0,
    TaskType.quiz: 3.0,
    TaskType.exam: 10.0,
    TaskType.self_study: 2.0,
}
GUESSED_CONFIDENCE = 0.5  # a task that still has the default hours of its type: nobody measured it
CREDITED = (SessionStatus.done, SessionStatus.partial)
# R33: work of this size, due this many days after it was added, gets in-between targets
TARGET_MIN_MINUTES = 6 * 60
TARGET_MIN_DAYS = 7
TARGET_SHARES = (25, 50, 75)  # % of the work
# R39: a review of a weak topic
REVIEW_MIN = 30
REVIEW_WITHIN_DAYS = 3  # after the topic became weak
REVIEW_AGAIN_DAYS = 7  # a finished review gives the student time to answer questions again
MAX_REVIEWS = 3  # at a time, the weakest topics first
# A14: due Quiz game cards come back as one short review mission per chosen Book
CARD_MIN_PER_REVIEW = 1.0
CARD_REVIEW_MIN, CARD_REVIEW_MAX = 15, 30
# R40: more time for what the student is weak at, less for what they know
WEAK_FACTOR, STRONG_FACTOR = 1.25, 0.8


def ceil_grid(minutes: float) -> int:
    """Round up to the 15-minute grid."""
    return int(-(-minutes // GRID_MIN) * GRID_MIN)


def length(session: StudySession) -> int:
    """Minutes between a session's start and end."""
    return _minute(session.end) - _minute(session.start)


def _minute(t: time) -> int:
    return t.hour * 60 + t.minute


def session_key(session: StudySession) -> str:
    """Which work item a session belongs to. A task's session keeps its task's key also when the
    work comes from the task's linked Book."""
    if session.task_id is not None:
        return f"task:{session.task_id}"
    if session.kind == SessionKind.weak_review:
        return f"review:{session.asset_id}"
    if session.kind == SessionKind.review:  # due cards of the Quiz game (A14)
        return f"cards:{session.book_id}"
    return f"book:{session.book_id}"


def item_order(item: WorkItem) -> tuple[int, int]:
    """Tasks by id, then Books, then reviews: ties never depend on the order of the input (R46)."""
    if item.kind == SessionKind.weak_review:
        return 2, item.parts[0].asset_id
    if item.kind == SessionKind.review:
        return 3, item.book_id or 0
    return int(item.task_id is None), item.task_id or item.book_id or 0


# --- Work items --------------------------------------------------------------------------------


def _task_item(task: Task) -> WorkItem:
    """An open task; its minutes are what `hours_done` leaves of `est_hours`."""
    guessed = task.est_hours == DEFAULT_HOURS[task.type]
    return WorkItem(
        key=f"task:{task.id}",
        kind=SessionKind.task,
        task_id=task.id,
        subject=f"course:{task.course_id}",
        title=task.title,
        type=task.type,
        priority=task.priority,
        optional=task.optional,
        deadline=task.deadline,
        minutes=max(round(task.est_hours * 60) - round(task.hours_done * 60), 0),
        confidence=GUESSED_CONFIDENCE if guessed else 1,
        since=task.created_at,
        total=round(task.est_hours * 60),
    )


def studied(book: WorkItem, sessions: list[StudySession]) -> WorkItem:
    """Take the minutes already studied off the Book's unfinished assets. A finished session pays
    for the asset it started with and then the next ones; when that asset is done by now, the
    session is already paid for."""
    left = [part.minutes for part in book.parts]
    places = {part.asset_id: n for n, part in enumerate(book.parts)}
    for session in sorted(sessions, key=lambda s: (s.on_date, s.start, s.id)):
        if session.book_id != book.book_id or session.status not in CREDITED:
            continue
        if session.kind == SessionKind.weak_review:  # studied again, the Book is not shorter
            continue
        minutes = session.actual_minutes
        minutes = float(length(session) if minutes is None else minutes)
        for n in range(places.get(session.asset_id, len(left)), len(left)):
            paid = min(minutes, left[n])
            left[n] -= paid
            minutes -= paid
    parts = [
        part.model_copy(update={"minutes": minutes})
        for part, minutes in zip(book.parts, left, strict=True)
        if minutes > 0
    ]
    total = ceil_grid(sum(part.minutes for part in parts))
    total = max(total, MIN_SESSION_MIN) if total else 0  # a 5-minute note still takes a session
    return book.model_copy(update={"parts": parts, "minutes": total})


def work_items(
    tasks: list[Task], books: list[WorkItem], sessions: list[StudySession]
) -> list[WorkItem]:
    """Everything to plan: open tasks and chosen Books (R20), `sessions` = the plan so far.

    A chosen Book linked to a task is planned for that task: the earlier deadline of the two, and
    the larger of the two amounts of work, so it is never counted twice (R22). When several tasks
    link to one Book, the first deadline takes it.
    """
    open_books = {b.book_id: studied(b, sessions) for b in books}
    items = []
    for task in sorted(tasks, key=lambda t: (t.deadline, t.id)):
        if task.status == TaskStatus.done:
            continue
        item = _task_item(task)
        book = _take(open_books, task)
        if book is not None and book.minutes:
            deadline = min(d for d in (item.deadline, book.deadline) if d is not None)
            larger = item if item.minutes >= book.minutes else book
            item = item.model_copy(
                update={
                    "book_id": book.book_id,
                    "deadline": deadline,
                    "minutes": larger.minutes,
                    "confidence": larger.confidence,
                    "parts": book.parts,
                }
            )
        items.append(item)
    items += [book for book in open_books.values() if book.minutes]
    return sorted(items, key=item_order)


def _parts_minutes(parts: list[WorkPart]) -> int:
    total = ceil_grid(sum(part.minutes for part in parts))
    return max(total, MIN_SESSION_MIN) if total else 0


def _take(open_books: dict[int, WorkItem], task: Task) -> WorkItem | None:
    """The chosen Book's work that belongs to a task: all of it, or only the assets the task
    links to (A06); the rest of the Book stays its own work item."""
    book = open_books.get(task.book_id) if task.book_id is not None else None
    if book is None:
        return None
    wanted = set(task.asset_ids)
    if not wanted:
        return open_books.pop(task.book_id)
    mine = [part for part in book.parts if part.asset_id in wanted]
    rest = [part for part in book.parts if part.asset_id not in wanted]
    open_books[task.book_id] = book.model_copy(
        update={"parts": rest, "minutes": _parts_minutes(rest)}
    )
    return book.model_copy(update={"parts": mine, "minutes": _parts_minutes(mine)})


def part_at(item: WorkItem, minutes_in: float) -> WorkPart | None:
    """The asset being studied `minutes_in` minutes into the item's work; None after the last one
    (or when the item has no Book)."""
    for part in item.parts:
        if minutes_in < part.minutes:
            return part
        minutes_in -= part.minutes
    return None


# --- Telling the student -----------------------------------------------------------------------


def targets(item: WorkItem, tz: tzinfo) -> list[DeadlineTarget]:
    """In-between dates of big work with a far deadline: a quarter of it after a quarter of the
    time, and so on (R33). They stay the same while the student works."""
    if item.deadline is None or item.since is None or item.total < TARGET_MIN_MINUTES:
        return []
    span = item.deadline - item.since
    if span.days < TARGET_MIN_DAYS:
        return []
    done = 100 * (1 - item.minutes / item.total)
    return [
        DeadlineTarget(
            percent=share,
            on_date=(item.since + span * share / 100).astimezone(tz).date(),
            done=done >= share,
        )
        for share in TARGET_SHARES
    ]


def broken_rules(sessions: list[StudySession], titles: dict[str, str]) -> list[BrokenRule]:
    """The rules broken by the missions ahead, per piece of work, the mildest first (R53)."""
    found: dict[tuple[str, PlanRule], BrokenRule] = {}
    for s in sorted(sessions, key=lambda s: (s.on_date, s.start)):
        if s.status != SessionStatus.planned:
            continue
        key = session_key(s)
        for rule in s.rules_broken:
            one = found.setdefault(
                (key, rule),
                BrokenRule(
                    rule=rule, task_id=s.task_id, book_id=s.book_id, title=titles.get(key, "")
                ),
            )
            if s.on_date not in one.dates:
                one.dates.append(s.on_date)
    order = list(PlanRule)
    return sorted(found.values(), key=lambda b: (b.dates[0], b.title, order.index(b.rule)))


# --- What moved (R44) --------------------------------------------------------------------------


def _slot(session: StudySession) -> tuple[date, time, time]:
    return session.on_date, session.start, session.end


def match_sessions(
    old: list[StudySession], new: list[StudySession]
) -> tuple[list[tuple[StudySession, StudySession]], list[StudySession], list[StudySession]]:
    """Pair the old planned sessions with the new ones of the same work: first those at the same
    time, then the rest in time order. Returns (pairs, removed, added)."""
    pairs, removed, added = [], [], []
    for key in sorted({session_key(s) for s in [*old, *new]}):
        before = sorted((s for s in old if session_key(s) == key), key=_slot)
        after = sorted((s for s in new if session_key(s) == key), key=_slot)
        same = {_slot(s) for s in before} & {_slot(s) for s in after}
        pairs += zip(
            [s for s in before if _slot(s) in same],
            [s for s in after if _slot(s) in same],
            strict=True,
        )
        before = [s for s in before if _slot(s) not in same]
        after = [s for s in after if _slot(s) not in same]
        pairs += zip(before, after, strict=False)
        removed += before[len(after) :]
        added += after[len(before) :]
    return pairs, removed, added


def plan_changes(
    old: list[StudySession], new: list[StudySession], titles: dict[str, str], reason: str
) -> list[PlanChange]:
    """What a replan moved, in date order, for the message to the student (R44)."""
    pairs, removed, added = match_sessions(old, new)

    def change(kind: str, before: StudySession | None, after: StudySession | None) -> PlanChange:
        one = before or after
        return PlanChange(
            session_id=before.id if before else None,
            title=titles.get(session_key(one), ""),
            change=kind,
            from_date=before.on_date if before else None,
            to_date=after.on_date if after else None,
            reason=reason,
        )

    changes = []
    for before, after in pairs:
        if _slot(before) == _slot(after):
            continue
        same_start = _slot(before)[:2] == _slot(after)[:2]
        changes.append(change("resized" if same_start else "moved", before, after))
    changes += [change("removed", s, None) for s in removed]
    changes += [change("added", None, s) for s in added]
    return sorted(changes, key=lambda c: (c.to_date or c.from_date, c.title, c.change))
