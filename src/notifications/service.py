"""In-app notifications: session reminders, deadline alerts, risk alerts (NTF-01..03, SET-04).

Notifications are created lazily when the app polls GET /notifications (about once a minute), so
no background scheduler is needed. `dedupe_key` + a unique constraint make each alert appear once.
"""

from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from src.db import utcnow
from src.models.schemas import (
    DeadlineState,
    NotificationPreferencesUpdate,
    NotificationType,
    PlanRule,
    RiskLevel,
    SessionKind,
    SessionStatus,
    StudyPreferences,
    TaskStatus,
)
from src.models.tables import (
    AssetRow,
    BookRow,
    CourseRow,
    NotificationPreferencesRow,
    NotificationRow,
    StudyPlanRow,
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
        "impossible": "{title} cannot be finished by {day}: {hours:.1f} h do not fit. Add free "
        "time, lower its hours or make it optional",
        "rules": "To finish {title} in time, your plan uses: {rules}",
        "review": "Review: {title}",
    },
    "vi": {
        "session": "{course}: {title} bắt đầu lúc {start}",
        "deadline": "{course}: {title} còn {days} ngày đến hạn",
        "deadline_hours": "{course}: {title} còn {hours} giờ đến hạn, làm ngay nhé",
        "risk": "{course}: {title} có nguy cơ trễ: cần {left:.1f} giờ, còn {free:.1f} giờ rảnh",
        "impossible": "{title} không kịp trước {day}: còn {hours:.1f} giờ chưa xếp được. Hãy thêm "
        "giờ rảnh, giảm số giờ hoặc đánh dấu không bắt buộc",
        "rules": "Để kịp {title}, lịch đã dùng: {rules}",
        "review": "Ôn lại: {title}",
    },
}
# R53: what the student is told when a rule was broken for a deadline. The mildest three (spare
# room, exam buffer day, one subject twice in a row) cost no rest, so they are only on the plan.
RULES = {
    "en": {
        PlanRule.class_buffer: "the time around classes ({days})",
        PlanRule.rest_time: "rest time ({days})",
        PlanRule.short_break: "shorter breaks ({days})",
        PlanRule.long_day: "longer days ({days})",
        PlanRule.rest_day: "a rest day ({days})",
    },
    "vi": {
        PlanRule.class_buffer: "giờ đệm quanh tiết học ({days})",
        PlanRule.rest_time: "giờ nghỉ ({days})",
        PlanRule.short_break: "giờ giải lao ngắn hơn ({days})",
        PlanRule.long_day: "ngày học dài hơn ({days})",
        PlanRule.rest_day: "ngày nghỉ ({days})",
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
        db.flush()  # the same alert may come twice in one refresh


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
            title = task and (task.name if isinstance(task, BookRow) else task.title)
            if s.kind == SessionKind.weak_review.value and s.asset_id is not None:
                title = text["review"].format(title=db.get(AssetRow, s.asset_id).title)
            if task and clock <= start <= clock + lead:
                body = text["session"].format(
                    course=courses.get(task.course_id, ""),
                    title=title,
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

    # tasks the planner checked: its answer counts, not the rough one below
    judged: set[int] = set()
    if prefs.deadline_alert and plan is not None:
        judged = _plan_alerts(db, user, plan, local)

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
            if task.id not in judged:  # v2 WP20: however far the deadline is (A23)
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


def _plan_alerts(db: Session, user: UserRow, plan: StudyPlanRow, local: datetime) -> set[int]:
    """What the planner found out: a deadline that cannot be met, however far it is (R54), and
    rules broken to meet one (R53). Once for every deadline, and again when other rules break.
    Returns the tasks the plan has judged."""
    from src.planner.service import plan_model

    lang = user.language if user.language in TEXT else "en"
    now = plan_model(db, plan)
    for risk in now.risks:
        if risk.state != DeadlineState.impossible or risk.deadline <= local:
            continue
        ref = f"{risk.task_id}" if risk.task_id else f"book:{risk.book_id}"
        due = risk.deadline.astimezone(local.tzinfo)
        body = TEXT[lang]["impossible"].format(
            title=risk.title, day=f"{due:%d/%m}", hours=risk.missing_minutes / 60
        )
        link = f"/schedule?task={risk.task_id}" if risk.task_id else "/schedule"
        _add(
            db,
            user,
            NotificationType.deadline_risk,
            body,
            link,
            f"risk:{ref}:{risk.deadline.astimezone(UTC).date()}",
        )
    told: dict[str, list[tuple[PlanRule, str]]] = {}
    titles: dict[str, str] = {}
    for one in now.rules_broken:
        if one.rule in RULES[lang]:
            ref = f"task:{one.task_id}" if one.task_id else f"book:{one.book_id}"
            days = ", ".join(f"{day:%d/%m}" for day in one.dates)
            told.setdefault(ref, []).append((one.rule, days))
            titles[ref] = one.title
    for ref, rules in told.items():
        names = "; ".join(RULES[lang][rule].format(days=days) for rule, days in rules)
        body = TEXT[lang]["rules"].format(title=titles[ref], rules=names)
        kinds = "+".join(sorted(rule.value for rule, _ in rules))
        _add(db, user, NotificationType.plan_changed, body, "/schedule", f"rules:{ref}:{kinds}")
    return {risk.task_id for risk in now.risks if risk.task_id is not None}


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
    row.opened_at = row.opened_at or utcnow()  # A23: opened → its hour worked
    db.commit()


def mark_all_read(db: Session, user: UserRow) -> None:
    """Mark every notification read (NTF-03)."""
    db.execute(update(NotificationRow).where(NotificationRow.user_id == user.id).values(read=True))
    db.commit()
