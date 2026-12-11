"""Notifications API routes. Owner: member 5. Contract: docs/api.md."""

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.deps import current_user, writable_user
from src.core import jobs
from src.db import get_db
from src.models.schemas import (
    Notification,
    NotificationPreferences,
    NotificationPreferencesUpdate,
)
from src.models.tables import NotificationPreferencesRow, NotificationRow, UserRow
from src.notifications import (
    service,
    timing,  # noqa: F401  registers the A23 job
)

router = APIRouter(tags=["notifications"])


@router.get("/notifications", response_model=list[Notification])
def get_notifications(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[NotificationRow]:
    """Due reminders and alerts, last 30 days, newest first (NTF-01..03). The app polls this
    about once a minute, so it also runs the student's due lazy jobs first (v2, D8)."""
    jobs.run_due(db, user)
    return service.list_notifications(db, user)


@router.post("/notifications/{notification_id}/read", status_code=204)
def mark_notification_read(
    notification_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    """Mark one notification read (NTF-03)."""
    service.mark_read(db, user, notification_id)


@router.post("/notifications/read-all", status_code=204)
def mark_all_notifications_read(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    """Mark every notification read (NTF-03)."""
    service.mark_all_read(db, user)


@router.get("/settings/notification-preferences", response_model=NotificationPreferences)
def get_notification_preferences(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> NotificationPreferencesRow:
    """Notification settings (SET-04)."""
    return service.preferences(db, user)


@router.patch("/settings/notification-preferences", response_model=NotificationPreferences)
def update_notification_preferences(
    body: NotificationPreferencesUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> NotificationPreferencesRow:
    """Toggle notification types and lead time (SET-04)."""
    return service.update_preferences(db, user, body)
