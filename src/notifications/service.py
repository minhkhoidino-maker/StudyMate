"""In-app notifications: session reminders, deadline alerts, risk alerts (NTF-01..03, SET-04).

Notifications are created lazily when the app polls GET /notifications (about once a minute), so
no background scheduler is needed. `dedupe_key` + a unique constraint make each alert appear once.
"""

from datetime import datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from src.db import utcnow
from src.models.schemas import (
    NotificationPreferencesUpdate,
    NotificationType,
    RiskLevel,
    SessionStatus,
    StudyPreferences,
    TaskStatus,
)
from src.models.tables import (
    BookRow,
    CourseRow,
    NotificationPreferencesRow,
    NotificationRow,
    StudyPreferencesRow,
    StudySessionRow,
    TaskRow,
    UserRow,
)

KEEP_DAYS = 30  # NTF-03
# NTF-02: alerts 3 days and 1 day before every deadline; NTF-05: and 2 hours before, nearest
# first. Created lazily on GET /notifications like every alert (ADR 0005), so the 2-hour alert
# appears at the first poll inside the last two hours. Only the nearest threshold reached is
# added: a task created 20 h before its deadline gets the 1-day alert, never "due in 3 days".
ALERTS = (("2h", timedelta(hours=2)), ("1d", timedelta(days=1)), ("3d", timedelta(days=3)))

TEXT = {
    "en": {
        "session": "{course}: {title} starts at {start}",
        "deadline": "{course}: {title} is due in {days} day(s)",
        "deadline_hours": "{course}: {title} is due in {hours} hours: finish it now",
        "risk": "{course}: {title} is at risk: {left:.1f} h needed, {free:.1f} h free",
    },
    "vi": {
        "session": "{course}: {title} bắt đầu lúc {start}",
        "deadline": "{course}: {title} còn {days} ngày đến hạn",
        "deadline_hours": "{course}: {title} còn {hours} giờ đến hạn, làm ngay nhé",
        "risk": "{course}: {title} có nguy cơ trễ: cần {left:.1f} giờ, còn {free:.1f} giờ rảnh",
    },
}


def preferences(db: Session, user: UserRow) -> NotificationPreferencesRow:
    """The user's notification settings, created with defaults if missing (SET-04)."""
    prefs = db.get(NotificationPreferencesRow, user.id)
    if prefs is None:
        prefs = NotificationPreferencesRow(user_id=user.id)
        db.add(prefs)
        db.commit()
    return prefs


def update_preferences(
    db: Session, user: UserRow, body: NotificationPreferencesUpdate
) -> NotificationPreferencesRow:
    """Toggle notification types and the reminder lead time (SET-04)."""
    prefs = preferences(db, user)
    for field, value in body.model_dump(exclude_unset=True).items():
        if value is not None:
            setattr(prefs, field, value)
    db.commit()
    return prefs


def _add(
    db: Session, user: UserRow, kind: NotificationType, text: str, link: str, key: str
) -> None:
    exists = db.scalar(
        select(NotificationRow.id).where(
            NotificationRow.user_id == user.id, NotificationRow.dedupe_key == key
        )
    )
    if exists is None:
        db.add(
            NotificationRow(
                user_id=user.id, type=kind.value, text=text[:300], link=link, dedupe_key=key
            )
        )


def refresh(db: Session, user: UserRow, now: datetime | None = None) -> None:
    """Create due reminders and alerts, drop ones older than 30 days (NTF-01, NTF-02, NTF-03)."""
    from src.planner import scheduler
    from src.planner.service import current_plan_row, local_now, planner_slots

    prefs = preferences(db, user)
    text = TEXT.get(user.language, TEXT["en"])
    local = (now or utcnow()).astimezone(local_now().tzinfo)
    courses = {
        c.id: c.code for c in db.scalars(select(CourseRow).where(CourseRow.user_id == user.id))
    }
    tasks = {
        t.id: t
        for t in db.scalars(
            select(TaskRow).where(
                TaskRow.user_id == user.id, TaskRow.status != TaskStatus.done.value
            )
        )
    }

    plan = current_plan_row(db, user)
    if prefs.session_reminder and plan is not None:
        lead = timedelta(minutes=prefs.reminder_lead_minutes)
        clock = local.replace(tzinfo=None)
        for s in db.scalars(
            select(StudySessionRow).where(
                StudySessionRow.plan_id == plan.id,
                StudySessionRow.on_date == local.date(),
                StudySessionRow.status == SessionStatus.planned.value,
            )
        ):
            start = datetime.combine(s.on_date, s.start)
            task = tasks.get(s.task_id)
            if s.task_id is None and s.book_id is not None:  # a Book the student scheduled (R20)
                task = db.get(BookRow, s.book_id)
            if task and clock <= start <= clock + lead:
                body = text["session"].format(
                    course=courses.get(task.course_id, ""),
                    title=task.name if isinstance(task, BookRow) else task.title,
                    start=s.start.strftime("%H:%M"),
                )
                _add(
                    db,
                    user,
                    NotificationType.session_reminder,
                    body,
                    f"/schedule?session={s.id}",
                    f"session:{s.id}:{s.on_date}:{s.start}",
                )

    if prefs.deadline_alert:
        slots = planner_slots(db, user)
        study = db.get(StudyPreferencesRow, user.id)  # the same inputs as the dashboard (BUG-13)
        study_prefs = StudyPreferences.model_validate(study) if study else None
        for task in tasks.values():
            left = task.deadline - local
            if left.total_seconds() <= 0:
                continue
            course = courses.get(task.course_id, "")
            label, window = next(((k, w) for k, w in ALERTS if left <= w), (None, None))
            if label is not None:  # the nearest threshold reached (BUG-06)
                if window < timedelta(days=1):
                    hours = round(window.total_seconds() / 3600)
                    body = text["deadline_hours"].format(
                        course=course, title=task.title, hours=hours
                    )
                else:
                    body = text["deadline"].format(
                        course=course, title=task.title, days=max(left // timedelta(days=1), 1)
                    )
                _add(
                    db,
                    user,
                    NotificationType.deadline_alert,
                    body,
                    f"/schedule?task={task.id}",
                    f"deadline:{task.id}:{label}",
                )
            if left <= timedelta(days=7):
                hours_left = max(task.est_hours - task.hours_done, 0)
                free = scheduler.free_hours_before(local, task.deadline, slots, prefs=study_prefs)
                if scheduler.risk_level(hours_left, free) == RiskLevel.red:
                    body = text["risk"].format(
                        course=course, title=task.title, left=hours_left, free=free
                    )
                    _add(
                        db,
                        user,
                        NotificationType.deadline_risk,
                        body,
                        f"/schedule?task={task.id}",
                        f"risk:{task.id}:{task.deadline.date()}",
                    )

    db.execute(
        delete(NotificationRow).where(
            NotificationRow.user_id == user.id,
            NotificationRow.created_at < utcnow() - timedelta(days=KEEP_DAYS),
        )
    )
    db.commit()


def list_notifications(db: Session, user: UserRow) -> list[NotificationRow]:
    """Refresh, then return the last 30 days, newest first (NTF-03)."""
    refresh(db, user)
    query = select(NotificationRow).where(NotificationRow.user_id == user.id)
    return list(
        db.scalars(query.order_by(NotificationRow.created_at.desc(), NotificationRow.id.desc()))
    )


def mark_read(db: Session, user: UserRow, notification_id: int) -> None:
    """Mark one notification read (NTF-03)."""
    row = db.get(NotificationRow, notification_id)
    if row is None or row.user_id != user.id:
        from src.core.errors import AppError

        raise AppError("NOT_FOUND", "Notification not found", 404)
    row.read = True
    db.commit()


def mark_all_read(db: Session, user: UserRow) -> None:
    """Mark every notification read (NTF-03)."""
    db.execute(update(NotificationRow).where(NotificationRow.user_id == user.id).values(read=True))
    db.commit()
