"""When to send a reminder that is not urgent (A23, v2 WP20).

Each hour of the student's study window has a Beta(opened + 1, ignored + 1) belief: a
notification counts as opened when the student opened it within OPEN_WINDOW, as ignored after
that. One sample per hour, the highest wins (Thompson sampling): good hours are used more, the
others are still tried now and then. Urgent messages (a deadline that cannot be met, R54) never
wait. Spec: docs/v2/04 Algorithms/A23 Notification timing.md.
"""

import random
from datetime import date, datetime, timedelta

OPEN_WINDOW = timedelta(hours=3)
DEFAULT_HOURS = range(7, 22)  # study window when the student set none


def beliefs(sent: list[tuple[datetime, datetime | None]], now: datetime, zone) -> dict[int, list]:
    """(opened, ignored) per local hour from (created_at, opened_at) of past notifications."""
    found: dict[int, list] = {}
    for created, opened in sent:
        hour = created.astimezone(zone).hour
        counts = found.setdefault(hour, [0, 0])
        if opened is not None and opened - created <= OPEN_WINDOW:
            counts[0] += 1
        elif now - created > OPEN_WINDOW:
            counts[1] += 1
    return found


def pick_hour(stats: dict[int, list], hours: list[int], rng: random.Random) -> int:
    """The hour with the highest sample of its Beta belief (A23 step 2)."""
    best, value = hours[0], -1.0
    for hour in hours:
        opened, ignored = stats.get(hour, [0, 0])
        sample = rng.betavariate(opened + 1, ignored + 1)
        if sample > value:
            best, value = hour, sample
    return best


def window(start, end) -> list[int]:
    """Hours of the study window (A23 step 4)."""
    if start is None or end is None:
        return list(DEFAULT_HOURS)
    hours = list(range(start.hour, end.hour + (end.minute > 0)))
    return hours or list(DEFAULT_HOURS)


def hour_of_day(db, user, day: date, zone) -> int:
    """Today's hour for non-urgent reminders, the same all day (seeded by user and day)."""
    from sqlalchemy import select

    from src.db import utcnow
    from src.models.tables import NotificationRow, StudyPreferencesRow

    rows = db.execute(
        select(NotificationRow.created_at, NotificationRow.opened_at).where(
            NotificationRow.user_id == user.id
        )
    ).all()
    now = utcnow()

    def aware(moment):
        from datetime import UTC

        return moment if moment is None or moment.tzinfo else moment.replace(tzinfo=UTC)

    stats = beliefs([(aware(c), aware(o)) for c, o in rows], now, zone)
    prefs = db.get(StudyPreferencesRow, user.id)
    hours = window(getattr(prefs, "preferred_start", None), getattr(prefs, "preferred_end", None))
    return pick_hour(stats, hours, random.Random(f"{user.id}:{day.isoformat()}"))


REVIEW_TEXT = {
    "en": "{n} flash cards are due for review today: a short Quiz game keeps them fresh.",
    "vi": "Hôm nay có {n} thẻ cần ôn: chơi Luyện liên tục một chút để nhớ lâu.",
}


def _register() -> None:
    from src.core import jobs

    @jobs.register("a23_review_due", every=timedelta(minutes=30))
    def review_due(db, user, now: datetime) -> None:
        """One "cards are due" reminder a day, at the hour that worked best for this student;
        never on a rest day (A23, Quiz game)."""
        from src.models.schemas import NotificationType, StudyPreferences
        from src.models.tables import StudyPreferencesRow
        from src.notifications.service import _add
        from src.planner import scheduler
        from src.planner.service import local_now
        from src.practice.quiz import due_cards

        local = local_now()
        row = db.get(StudyPreferencesRow, user.id)
        if row is not None and scheduler.is_rest_day(StudyPreferences.model_validate(row),
                                                     local.date()):  # fmt: skip
            return
        if local.hour != hour_of_day(db, user, local.date(), local.tzinfo):
            return
        end = datetime.combine(local.date(), datetime.max.time(), local.tzinfo)
        count = sum(due_cards(db, user, end).values())
        if count == 0:
            return
        text = REVIEW_TEXT.get(user.language, REVIEW_TEXT["en"]).format(n=count)
        _add(db, user, NotificationType.review_due, text, "/quiz", f"review:{local.date()}")
        db.commit()


_register()
