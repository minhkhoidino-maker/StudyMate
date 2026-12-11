"""Progress API routes. Owner: member 2. Contract: docs/api.md."""

from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from src.auth.deps import current_user
from src.db import get_db
from src.models.schemas import (
    CourseProgress,
    CourseReadiness,
    EquipUpdate,
    PurchaseCreate,
    Shop,
    StarProgress,
    TopicMastery,
    TopicState,
    Wallet,
    WeekProgress,
)
from src.models.tables import UserRow
from src.progress import mastery, service, shop, stars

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


@router.get("/progress/mastery", response_model=list[TopicState])
def get_mastery(
    course_id: int | None = None,
    book_id: int | None = None,
    weak_only: bool = False,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[TopicState]:
    """Mastery per asset the student answered questions on, weakest first (A08, WP07)."""
    return mastery.topic_states(db, user, course_id, book_id, weak_only)


@router.get("/progress/stars", response_model=StarProgress)
def get_stars(
    start: date | None = None,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> StarProgress:
    """Stars of a week with their labels, the levels and the streak (A15, A04, WP09)."""
    return stars.progress(db, user, start)


@router.get("/progress/courses", response_model=list[CourseProgress])
def get_courses(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[CourseProgress]:
    """Tasks and hours per course (PRG-03)."""
    return service.course_progress(db, user)


@router.get("/progress/readiness", response_model=list[CourseReadiness])
def get_readiness(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[CourseReadiness]:
    """How ready the student is for each course's exam (PRG-05)."""
    return service.course_readiness(db, user)


@router.get("/progress/wallet", response_model=Wallet)
def get_wallet(user: UserRow = Depends(current_user), db: Session = Depends(get_db)) -> Wallet:
    """Coins, answer streak, owned items and the penguin's outfit (PRG-06, PRG-08)."""
    result = shop.wallet(db, user)
    db.commit()  # the first visit creates the empty wallet
    return result


@router.get("/progress/shop", response_model=Shop)
def get_shop(user: UserRow = Depends(current_user), db: Session = Depends(get_db)) -> Shop:
    """The shop as it is today, with seasonal items and the wallet (PRG-07, PRG-08)."""
    result = shop.shop(db, user)
    db.commit()
    return result


@router.post("/progress/shop/buy", response_model=Wallet)
def buy_item(
    body: PurchaseCreate, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> Wallet:
    """Spend coins on a boost or a skin (PRG-07)."""
    return shop.buy(db, user, body.item_id)


@router.put("/progress/wallet/equipped", response_model=Wallet)
def put_equipped(
    body: EquipUpdate, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> Wallet:
    """Choose what the penguin wears: owned skins, one per slot (PRG-08)."""
    return shop.set_equipped(db, user, body.equipped)
