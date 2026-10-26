"""Progress API routes. Owner: member 2. Contract: docs/api.md."""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.deps import current_user
from src.db import get_db
from src.models.schemas import CourseProgress, TopicMastery, WeekProgress
from src.models.tables import UserRow
from src.progress import service

router = APIRouter(tags=["progress"])


@router.get("/progress/week", response_model=WeekProgress)
def get_week(
    start: date | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> WeekProgress:
    """Planned vs actual minutes per day, plus the streak (PRG-01, DSH-06)."""
    return service.week_progress(db, user, start)


@router.get("/progress/topics", response_model=list[TopicMastery])
def get_topics(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[TopicMastery]:
    """Accuracy per exam topic (PRG-02)."""
    return service.topic_mastery(db, user)


@router.get("/progress/courses", response_model=list[CourseProgress])
def get_courses(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[CourseProgress]:
    """Tasks and hours per course (PRG-03)."""
    return service.course_progress(db, user)
