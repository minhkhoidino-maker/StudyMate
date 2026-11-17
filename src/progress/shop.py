"""Wallet, coins, shop and the penguin's skins, stored per user (PRG-06, PRG-07, PRG-08).

The rules (prices, bonus steps, seasons) are pure functions in rewards.py; this module only
reads and writes the user's own rows.
"""

from datetime import date
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.core.config import get_settings
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import (
    Answer,
    AttemptReward,
    CoinEvent,
    CoinReason,
    ItemKind,
    OwnedItem,
    Shop,
    Wallet,
)
from src.models.tables import CoinEventRow, OwnedItemRow, UserRow, WalletRow
from src.progress import rewards

RECENT_EVENTS = 10


def local_today() -> date:
    """Today's date in APP_TIMEZONE: seasons start at local midnight (PRG-08)."""
    return utcnow().astimezone(ZoneInfo(get_settings().APP_TIMEZONE)).date()


def _wallet_row(db: Session, user_id: int) -> WalletRow:
    row = db.get(WalletRow, user_id)
    if row is None:
        row = WalletRow(
            user_id=user_id, coins=0, answer_streak=0, best_answer_streak=0, equipped=[]
        )
        db.add(row)
        db.flush()
    return row


def _owned_rows(db: Session, user_id: int) -> dict[str, OwnedItemRow]:
    rows = db.scalars(select(OwnedItemRow).where(OwnedItemRow.user_id == user_id))
    return {row.item_id: row for row in rows}


def _event(db: Session, user_id: int, amount: int, reason: CoinReason, **extra) -> None:
    db.add(CoinEventRow(user_id=user_id, amount=amount, reason=reason.value, **extra))


def wallet(db: Session, user: UserRow) -> Wallet:
    """Coins, the answer streak, owned items and what the penguin wears (PRG-06, PRG-08)."""
    row = _wallet_row(db, user.id)
    owned = [
        OwnedItem(item_id=r.item_id, quantity=r.quantity)
        for r in _owned_rows(db, user.id).values()
        if r.quantity > 0
    ]
    events = db.scalars(
        select(CoinEventRow)
        .where(CoinEventRow.user_id == user.id)
        .order_by(CoinEventRow.id.desc())
        .limit(RECENT_EVENTS)
    )
    return Wallet(
        coins=row.coins,
        answer_streak=row.answer_streak,
        best_answer_streak=row.best_answer_streak,
        owned=sorted(owned, key=lambda o: o.item_id),
        equipped=list(row.equipped or []),
        recent=[CoinEvent.model_validate(e) for e in events],
    )


def shop(db: Session, user: UserRow, today: date | None = None) -> Shop:
    """The catalogue as it is today, with the user's wallet (PRG-07, PRG-08)."""
    return Shop(items=rewards.catalogue(today or local_today()), wallet=wallet(db, user))


def buy(db: Session, user: UserRow, item_id: str, today: date | None = None) -> Wallet:
    """Spend coins on one item (PRG-07). A skin is bought once; a boost stacks to max_owned."""
    item = next((i for i in rewards.catalogue(today or local_today()) if i.id == item_id), None)
    if item is None:
        raise AppError("NOT_FOUND", "Item not found", 404)
    if not item.on_sale:
        raise AppError("NOT_ON_SALE", "This item is only on sale in its season", 409)
    row = _wallet_row(db, user.id)
    owned = _owned_rows(db, user.id).get(item_id)
    have = owned.quantity if owned else 0
    if have >= item.max_owned:
        message = "You already own this" if item.kind == ItemKind.skin else "You hold the most"
        raise AppError("ALREADY_OWNED", message, 409)
    if row.coins < item.price:
        raise AppError(
            "NOT_ENOUGH_COINS", "Not enough coins", 409, {"missing": item.price - row.coins}
        )
    row.coins -= item.price
    if owned is None:
        db.add(OwnedItemRow(user_id=user.id, item_id=item_id, quantity=1))
    else:
        owned.quantity += 1
    _event(db, user.id, -item.price, CoinReason.purchase, item_id=item_id)
    db.commit()
    return wallet(db, user)


def set_equipped(db: Session, user: UserRow, item_ids: list[str]) -> Wallet:
    """Dress the penguin: owned skins only, one per slot (PRG-08)."""
    owned = {i for i, r in _owned_rows(db, user.id).items() if r.quantity > 0}
    try:
        equipped = rewards.check_equipped(item_ids, owned)
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", str(exc), 422) from exc
    _wallet_row(db, user.id).equipped = equipped
    db.commit()
    return wallet(db, user)


def owned_count(db: Session, user_id: int, item_id: str) -> int:
    """How many of one item the user holds (PRG-07)."""
    row = _owned_rows(db, user_id).get(item_id)
    return row.quantity if row else 0


def use_item(db: Session, user_id: int, item_id: str, count: int = 1) -> None:
    """Use up boosts the caller has checked are owned (PRG-07). Does not commit."""
    if count <= 0:
        return
    row = _owned_rows(db, user_id)[item_id]
    row.quantity = max(row.quantity - count, 0)


def reward_attempt(
    db: Session, user_id: int, attempt_id: int, answers: list[Answer]
) -> AttemptReward:
    """Pay the coins for a submitted attempt and move the answer streak (PRG-06, PRG-07).

    Streak shields and a "double coins" boost are used automatically when owned; the double is
    used only when the attempt earns coins. Does not commit: the caller closes the attempt.
    """
    row = _wallet_row(db, user_id)
    shields = owned_count(db, user_id, rewards.SHIELD)
    double = owned_count(db, user_id, rewards.DOUBLE) > 0
    result = rewards.reward(answers, row.answer_streak, shields, double)
    if not result.total:
        result = result.model_copy(update={"doubled": False})
    use_item(db, user_id, rewards.SHIELD, result.shield_used)
    if result.doubled:
        use_item(db, user_id, rewards.DOUBLE)
    row.answer_streak = result.streak_after
    row.best_answer_streak = max(row.best_answer_streak, result.streak_after)
    if result.total:
        row.coins += result.total
        earned = result.total - result.streak_bonus * (2 if result.doubled else 1)
        _event(db, user_id, earned, CoinReason.attempt_done, attempt_id=attempt_id)
        if result.streak_bonus:
            bonus = result.total - earned
            _event(db, user_id, bonus, CoinReason.streak_bonus, attempt_id=attempt_id)
    return result
