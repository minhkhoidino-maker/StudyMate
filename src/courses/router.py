"""Course API routes. Owner: member 5. Contract: docs/api.md."""

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.auth.deps import current_user, writable_user
from src.core.errors import AppError
from src.db import get_db
from src.models.schemas import Course, CourseCreate, CourseUpdate, PlanReason
from src.models.tables import CourseRow, UserRow
from src.planner.service import replan

router = APIRouter(tags=["courses"])


def get_owned_course(db: Session, user: UserRow, course_id: int) -> CourseRow:
    """Return the user's course or raise 404."""
    course = db.get(CourseRow, course_id)
    if course is None or course.user_id != user.id:
        raise AppError("NOT_FOUND", "Course not found", 404)
    return course


def check_code_free(db: Session, user: UserRow, code: str, except_id: int | None = None) -> None:
    """Refuse a second active course with the same code, ignoring case and spaces (SET-01).
    Archived courses don't count, so a code can be reused after archiving."""
    wanted = code.strip().lower()
    query = select(CourseRow).where(CourseRow.user_id == user.id, CourseRow.archived.is_(False))
    for other in db.scalars(query):
        if other.id != except_id and other.code.strip().lower() == wanted:
            raise AppError(
                "COURSE_CODE_TAKEN",
                f"You already have a course with the code {other.code}",
                409,
                {"course_id": other.id},
            )


@router.get("/courses", response_model=list[Course])
def list_courses(
    include_archived: bool = False,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[CourseRow]:
    """List the user's courses (SET-01)."""
    query = select(CourseRow).where(CourseRow.user_id == user.id)
    if not include_archived:
        query = query.where(CourseRow.archived.is_(False))
    return list(db.scalars(query.order_by(CourseRow.code)))


@router.post("/courses", response_model=Course, status_code=201)
def create_course(
    body: CourseCreate, user: UserRow = Depends(writable_user), db: Session = Depends(get_db)
) -> CourseRow:
    """Add a course (SET-01, ACC-06)."""
    check_code_free(db, user, body.code)
    course = CourseRow(user_id=user.id, **body.model_dump())
    db.add(course)
    db.commit()
    return course


@router.patch("/courses/{course_id}", response_model=Course)
def update_course(
    course_id: int,
    body: CourseUpdate,
    user: UserRow = Depends(writable_user),
    db: Session = Depends(get_db),
) -> CourseRow:
    """Rename, recolor or archive a course (SET-01)."""
    course = get_owned_course(db, user, course_id)
    changes = body.model_dump(exclude_unset=True)
    archived = changes.get("archived", course.archived)
    if not archived and ("code" in changes or "archived" in changes):
        check_code_free(db, user, changes.get("code", course.code), except_id=course.id)
    was_archived = course.archived
    for field, value in changes.items():
        setattr(course, field, value)
    db.commit()
    if course.archived != was_archived:
        replan(db, user, PlanReason.course_changed)
    return course
