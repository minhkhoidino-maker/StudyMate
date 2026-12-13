"""Measure an asset with what the database knows about its student (v2 WP06): A01 next to the
student's other assets, the A10 blend with their rating, A21 "is it real work", and the A17 check
by AI, which runs as a lazy job so that saving an asset never waits for it.
"""

from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, load_prompt
from src.books import blend, effort
from src.books.measure import features, measure, time_factor_of
from src.core import jobs
from src.db import utcnow
from src.models.schemas import AssetMeasure, ChangedBy, LinkKind, MeasureProposal
from src.models.tables import (
    AssetLinkRow,
    AssetRow,
    AssetVersionRow,
    BookRow,
    RefereeLogRow,
    UserRow,
)
from src.progress.study_time import asset_minutes
from src.referee import review
from src.referee.service import input_hash
from src.safeguards.source_tag import source_tag

MAX_PEERS = 30  # assets of the same Course the difficulty is compared with
MAX_COMPARED = 300  # newest assets checked for a copy
AI_CHECK_EVERY = timedelta(hours=6)  # one asset each time
AI_CHECK_DAYS = 7
MAX_AI_CHARS = 6000


def _text(row: Any) -> str:
    from src.books.assets import asset_text  # assets imports this module

    return asset_text(row)


def _identity(row: Any) -> str:
    """The text used to find copies; a photo, video or file is also told apart by its file."""
    content = row.content or {}
    mark = content.get("file_id") if content.get("format") in ("image", "video", "file") else None
    return f"{_text(row)} file{mark} id{mark}" if mark else _text(row)


def _peers(db: Session, asset: AssetRow) -> list[dict[str, float]]:
    """Difficulty features of the student's other assets in the same Course."""
    book = db.get(BookRow, asset.book_id)
    rows = db.scalars(
        select(AssetRow)
        .join(BookRow, BookRow.id == AssetRow.book_id)
        .where(
            BookRow.course_id == (book.course_id if book else None),
            AssetRow.user_id == asset.user_id,
            AssetRow.id != asset.id,
            AssetRow.deleted_at.is_(None),
            AssetRow.format.not_in(["video", "links", "file"]),
        )
        .order_by(AssetRow.id.desc())
        .limit(MAX_PEERS)
    )
    return [found for row in rows if (found := features(_text(row)))]


def _blend(db: Session, asset: AssetRow, result: AssetMeasure) -> None:
    """Fill the blended levels from the student's rating and their usual bias (A10)."""
    rating = asset.user_rating or {}
    rated: list[Any] = []
    if rating:
        query = select(AssetRow.user_rating, AssetRow.measure).where(
            AssetRow.user_id == asset.user_id,
            AssetRow.id != asset.id,
            AssetRow.user_rating.is_not(None),
        )
        rated = [(r, m) for r, m in db.execute(query.order_by(AssetRow.id)) if r and m]
    for side, level in (("hard", "difficulty_level"), ("long", "length_level")):
        pairs = [(r[side], m[level], m.get("confidence", 0)) for r, m in rated if r.get(side)]
        final, _ = blend.blend(
            rating.get(side), getattr(result, level), result.confidence, blend.learn_bias(pairs)
        )
        setattr(result, f"blended_{level}", final)


def _effort(
    db: Session, asset: AssetRow, changed_by: ChangedBy, seconds: float | None
) -> tuple[float, list[str]]:
    text = _identity(asset)
    others = [
        _identity(row)
        for row in db.scalars(  # the trash counts too: deleting and making it again is a copy
            select(AssetRow)
            .where(AssetRow.user_id == asset.user_id, AssetRow.id != asset.id)
            .order_by(AssetRow.id.desc())
            .limit(MAX_COMPARED)
        )
    ]
    versions = db.scalars(
        select(AssetVersionRow)
        .where(AssetVersionRow.asset_id == asset.id, AssetVersionRow.version < asset.version)
        .order_by(AssetVersionRow.version.desc())
    ).all()
    # Coming back to an older, longer version is no new work; growing step by step is.
    others += [old for row in versions[1:] if len(old := _identity(row)) >= len(text)]
    added = len(text)
    if versions:
        added -= len(_identity(versions[0]))
        if seconds is None:
            seconds = (utcnow() - versions[0].created_at).total_seconds()
    factor, why = effort.effort_factor(
        text,
        created_by=asset.created_by if not versions else "user",
        changed_by=changed_by if versions else ChangedBy.user,
        others=others,
        added_chars=added,
        seconds=seconds,
    )
    if factor:
        near = db.scalars(
            select(AssetRow)
            .where(AssetRow.book_id == asset.book_id, AssetRow.id != asset.id)
            .order_by(AssetRow.id.desc())
            .limit(MAX_PEERS)
        )
        if effort.is_off_topic(text, "\n".join(_text(row) for row in near)):
            why = [*why, "off_topic"]
    return factor, why


def measure_asset(
    db: Session,
    asset: AssetRow,
    changed_by: ChangedBy = ChangedBy.user,
    seconds: float | None = None,
) -> AssetMeasure:
    """Everything the app knows about an asset's size after its content changed (A01, A10, A21).
    `seconds` = how long the student edited, when the editor tells."""
    others = db.execute(
        select(AssetRow.id, AssetRow.measure).where(
            AssetRow.user_id == asset.user_id,
            AssetRow.id != asset.id,
            AssetRow.deleted_at.is_(None),
        )
    ).all()
    stored = [values for _, values in others if values and values.get("length_words")]
    real = asset_minutes(db, asset.user_id)  # A22: how long this student really needed
    timed = [
        (real[asset_id], values["completion_minutes"])
        for asset_id, values in sorted(others, key=lambda pair: pair[0])
        if asset_id in real and values and values.get("completion_minutes")
    ]
    needs = select(AssetLinkRow.id).where(
        AssetLinkRow.to_asset_id == asset.id, AssetLinkRow.kind == LinkKind.prerequisite.value
    )
    result = measure(
        asset,
        _text(asset),
        peers=_peers(db, asset),
        own_lengths=[values["length_words"] for values in stored],
        own_difficulties=[values["difficulty"] for values in stored],
        needs=len(db.scalars(needs).all()),
        time_factor=time_factor_of(timed),
        timed=len(timed),
    )
    result.effort_factor, result.effort_notes = _effort(db, asset, changed_by, seconds)
    result.measured_at = utcnow()
    _blend(db, asset, result)
    return result


def blend_again(db: Session, asset: AssetRow) -> None:
    """The student rated the asset: new final levels, the measurement itself stays (A10)."""
    if asset.measure:
        result = AssetMeasure.model_validate(asset.measure)
        _blend(db, asset, result)
        asset.measure = result.model_dump(mode="json")


# --- AI check (A17) ----------------------------------------------------------------------------


def _close(one: dict[str, float], other: dict[str, float]) -> bool:
    minutes = sorted((one["completion_minutes"], other["completion_minutes"]))
    return (
        abs(one["difficulty"] - other["difficulty"]) <= 0.15
        and abs(one["complexity"] - other["complexity"]) <= 0.15
        and minutes[1] <= minutes[0] * 1.25 + 1
    )


@jobs.register("a01_ai_check", every=AI_CHECK_EVERY)
def ai_check(db: Session, user: UserRow, now: datetime) -> None:
    """Ask AI about one recent asset the algorithm was least sure of. Both answers are only
    logged (shadow mode): the student's real study time will show who was closer (A01, WP12)."""
    logged = set(
        db.scalars(
            select(RefereeLogRow.input_hash).where(
                RefereeLogRow.user_id == user.id, RefereeLogRow.algorithm == "A01"
            )
        )
    )
    rows = db.scalars(
        select(AssetRow).where(
            AssetRow.user_id == user.id,
            AssetRow.deleted_at.is_(None),
            AssetRow.measure.is_not(None),
            AssetRow.updated_at >= now - timedelta(days=AI_CHECK_DAYS),
            AssetRow.format.not_in(["video", "links", "file"]),
        )
    )
    open_rows = [
        (values.confidence, row.id, row, values)
        for row in rows
        if row.measure and len(_text(row).split()) >= 30
        for values in [AssetMeasure.model_validate(row.measure)]
        if input_hash({"asset": row.id, "version": row.version}) not in logged
    ]
    if not open_rows:
        return
    _, _, asset, values = min(open_rows, key=lambda item: item[:2])
    names = ("difficulty", "complexity", "completion_minutes")

    def ask(client: LLMClient) -> dict[str, float]:
        found = client.generate_json(
            load_prompt("measure_asset"),
            source_tag(_text(asset)[:MAX_AI_CHARS], file=asset.title),
            MeasureProposal,
        )
        return found.model_dump(include=set(names))

    review(
        db,
        user,
        "A01",
        {"asset": asset.id, "version": asset.version},
        {name: getattr(values, name) for name in names},
        values.confidence,
        ask,
        same=_close,
    )
    db.commit()
