"""Coins, the answer streak, the shop catalogue and seasonal items: pure functions, no database
(PRG-06, PRG-07, PRG-08). The numbers live here so they are easy to tune before the demo."""

from datetime import date

from src.models.schemas import Answer, AttemptReward, ItemKind, ShopItem, SkinSlot

BASE_COINS = 10  # PRG-06: for finishing an attempt
MIN_ANSWERED = 3  # an attempt with fewer real answers earns nothing (no coin farming)
STREAK_STEP = 10  # every 10 right answers in a row...
STREAK_BONUS = 5  # ...earn 5 coins per step reached: 10 → +5, 20 → +10, 30 → +15
STREAK_BONUS_MAX = 25

SHIELD = "streak_shield"
DOUBLE = "double_coins"
FIFTY = "fifty_fifty"

# Seasons repeat every year: (first month, first day, last month, last day).
SEASONS: dict[str, tuple[int, int, int, int]] = {
    "christmas": (12, 1, 12, 31),
    "tet": (1, 20, 2, 28),
}


def _item(id: str, kind: ItemKind, price: int, **extra) -> ShopItem:
    return ShopItem(id=id, kind=kind, price=price, **extra)


CATALOGUE: list[ShopItem] = [
    # Boosts: used up, stack a few
    _item(SHIELD, ItemKind.boost, 30, max_owned=3),
    _item(DOUBLE, ItemKind.boost, 40, max_owned=3),
    _item(FIFTY, ItemKind.boost, 15, max_owned=5),
    # Skins: kept, one per slot
    _item("glasses", ItemKind.skin, 35, slot=SkinSlot.face),
    _item("bow_tie", ItemKind.skin, 30, slot=SkinSlot.neck),
    _item("scarf", ItemKind.skin, 45, slot=SkinSlot.neck),
    _item("beanie", ItemKind.skin, 50, slot=SkinSlot.head),
    _item("grad_cap", ItemKind.skin, 120, slot=SkinSlot.head),
    _item("hoodie", ItemKind.skin, 80, slot=SkinSlot.body),
    # Limited: only on sale in their season; owned ones are kept forever
    _item("santa_hat", ItemKind.skin, 60, slot=SkinSlot.head, season="christmas"),
    _item("xmas_sweater", ItemKind.skin, 90, slot=SkinSlot.body, season="christmas"),
    _item("ao_dai", ItemKind.skin, 90, slot=SkinSlot.body, season="tet"),
]
BY_ID = {item.id: item for item in CATALOGUE}


def season_window(season: str, today: date) -> tuple[date, date]:
    """This season's dates around today: the current window, or the next one (PRG-08)."""
    m1, d1, m2, d2 = SEASONS[season]
    for year in (today.year - 1, today.year, today.year + 1):
        start = date(year, m1, d1)
        end = date(year + (1 if (m2, d2) < (m1, d1) else 0), m2, d2)
        if today <= end:
            return start, end
    raise ValueError(season)  # unreachable: next year's window always ends after today


def catalogue(today: date) -> list[ShopItem]:
    """The shop as it is today: seasonal items carry their dates and whether they are on sale."""
    items = []
    for item in CATALOGUE:
        if item.season is None:
            items.append(item)
            continue
        start, end = season_window(item.season, today)
        items.append(
            item.model_copy(
                update={
                    "available_from": start,
                    "available_until": end,
                    "on_sale": start <= today <= end,
                }
            )
        )
    return items


def check_equipped(item_ids: list[str], owned: set[str]) -> list[str]:
    """Skins the penguin may wear: owned skins, one per slot; else ValueError (PRG-08)."""
    slots: set[SkinSlot] = set()
    for item_id in item_ids:
        item = BY_ID.get(item_id)
        if item is None or item.kind != ItemKind.skin or item.slot is None:
            raise ValueError(f"'{item_id}' is not a skin")
        if item_id not in owned:
            raise ValueError(f"you do not own '{item_id}'")
        if item.slot in slots:
            raise ValueError(f"two items for the {item.slot.value} slot")
        slots.add(item.slot)
    return list(dict.fromkeys(item_ids))


def streak_bonus(after_each: list[int]) -> int:
    """Bonus coins for every multiple of STREAK_STEP the streak reached in this attempt (PRG-06)."""
    total = 0
    for value in after_each:
        if value and value % STREAK_STEP == 0:
            total += min(STREAK_BONUS * value // STREAK_STEP, STREAK_BONUS_MAX)
    return total


def reward(answers: list[Answer], streak: int, shields: int, double: bool) -> AttemptReward:
    """Coins for one submitted attempt and the answer streak after it (PRG-06, PRG-07).

    `answers` are the counted answers in the order they were asked. An empty answer (skipped
    or not reached) leaves the streak alone. A wrong or partial answer resets it, unless a streak
    shield is left: then the shield is used up and the streak survives.
    """
    answered = [a for a in answers if a.answer.strip()]
    running: list[int] = []
    used = 0
    for answer in answered:
        if answer.credit == 1:
            streak += 1
        elif used < shields:
            used += 1
        else:
            streak = 0
        running.append(streak)
    if len(answered) < MIN_ANSWERED:
        return AttemptReward(shield_used=used, streak_after=streak)
    right = sum(1 for a in answered if a.credit == 1)
    bonus = streak_bonus(running)
    total = (BASE_COINS + right + bonus) * (2 if double else 1)
    return AttemptReward(
        base=BASE_COINS,
        right_answers=right,
        streak_bonus=bonus,
        doubled=double,
        shield_used=used,
        total=total,
        streak_after=streak,
    )
