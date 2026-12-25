"""Assets (v2, ADR 0020): the student's knowledge, one format each, on a Book's whiteboard.

Spec: docs/v2/02 Core objects/Asset.md. Seams: S1 `asset_text` (every algorithm reads any format
the same way) and S3 `create_asset` (exams, lectures, the schedule and the butler create assets
through it). Every change saves a version (restorable, kept 30 days); an asset belongs to one
Book and can be copied to another.
"""

import csv
import io
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from src.books import measuring, organize
from src.books.service import follow_plan, get_book_for
from src.core import jobs
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import (
    AiNote,
    AssetCreate,
    AssetLinkCreate,
    AssetOrigin,
    AssetSourceRef,
    AssetUpdate,
    ChangedBy,
    CsvImport,
    LinkAssetCreate,
    LinkKind,
    StarAction,
)
from src.models.tables import (
    AssetLinkRow,
    AssetRow,
    AssetVersionRow,
    BookRow,
    StudyPlanRow,
    StudySessionRow,
    TaskRow,
    UserRow,
)
from src.progress import stars

VERSION_DAYS = 30  # Asset note: versions are kept 30 days
MAX_CSV_CARDS = 2000


# --- Seam S1: one plain-text view of every format ---------------------------------------------


def asset_text(asset: Any) -> str:
    """Plain text of any asset, for A01, A06, A07 and A19 (seam S1). Accepts a row or a schema."""
    content = asset.content
    if hasattr(content, "model_dump"):
        content = content.model_dump()
    content = content or {}
    kind = content.get("format")
    lines: list[str] = [asset.title] if getattr(asset, "title", "") else []
    if kind == "text":
        lines.append(content.get("markdown", ""))
    elif kind == "quiz":
        for item in content.get("items", []):
            lines.append(f"{item.get('question', '')}\n{item.get('answer', '')}")
    elif kind == "comparison":
        for panel in content.get("panels", []):
            lines.append(panel.get("title", ""))
            lines.extend(panel.get("details", []))
    elif kind == "flashcard":
        for card in content.get("cards", []):
            lines.append(f"{card.get('front', '')} — {card.get('back', '')}")
    elif kind == "image":
        lines.append(content.get("ocr_text", ""))
        lines.extend(content.get("diagram_lines", []))
    elif kind == "video":
        lines.append(content.get("url") or "")
    elif kind == "links":
        for link in content.get("links", []):
            lines.append(f"{link.get('title', '')} {link.get('url', '')}".strip())
    elif kind == "file":
        lines.append(content.get("filename") or "")
        lines.append(content.get("description") or "")
    return "\n".join(line for line in lines if line and line.strip()).strip()


def _content_dict(asset: Any) -> dict[str, Any]:
    content = getattr(asset, "content", None)
    if hasattr(content, "model_dump"):
        content = content.model_dump()
    return content or {}


def asset_format(asset: Any) -> str:
    """Return the normalized format name of an asset (text, flashcard, comparison, ...)."""
    content = _content_dict(asset)
    fmt = content.get("format") or getattr(asset, "format", None) or "text"
    return str(fmt).strip().lower()


def _file_chunks_text(db: Session | None, file_id: int | None, limit: int = 2400) -> str:
    """Read extracted text chunks for an attached StoredFile, if available."""
    if db is None or not file_id:
        return ""
    from src.models.tables import ChunkRow

    rows = db.scalars(
        select(ChunkRow.text)
        .where(ChunkRow.file_id == file_id)
        .order_by(ChunkRow.page, ChunkRow.chunk_index)
        .limit(12)
    ).all()
    parts: list[str] = []
    used = 0
    for txt in rows:
        clean = str(txt or "").strip()
        if not clean:
            continue
        parts.append(clean)
        used += len(clean)
        if used >= limit:
            break
    return "\n\n".join(parts)[:limit].strip()


def ensure_image_read(db: Session | None, user: Any, asset: Any) -> Any:
    """On-demand OCR/Vision read for an unread image card with a file_id (saved for reuse)."""
    if (
        db is None
        or user is None
        or asset_format(asset) != "image"
        or not getattr(asset, "id", None)
    ):
        return asset
    content = _content_dict(asset)
    if content.get("unreadable") or content.get("read_by"):
        return asset
    if str(content.get("ocr_text", "")).strip() or any(
        str(x).strip() for x in content.get("diagram_lines", [])
    ):
        return asset
    if not content.get("file_id"):
        return asset
    try:
        from src.books.ocr import read_asset

        return read_asset(db, user, asset.id, only_new=True)
    except Exception:
        return asset


def is_ai_content_asset(asset: Any, db: Session | None = None) -> bool:
    """True when an asset carries real study content (excludes video/links & empty images/files)."""
    content = _content_dict(asset)
    kind = asset_format(asset)
    if kind == "text":
        return bool(str(content.get("markdown", "")).strip())
    if kind == "flashcard":
        return bool(content.get("cards"))
    if kind == "quiz":
        return bool(content.get("items"))
    if kind == "comparison":
        return bool(content.get("panels"))
    if kind == "image":
        has_ocr = bool(str(content.get("ocr_text", "")).strip())
        has_diagram = any(str(x).strip() for x in content.get("diagram_lines", []))
        return has_ocr or has_diagram
    if kind == "file":
        if str(content.get("description", "")).strip():
            return True
        return bool(_file_chunks_text(db, content.get("file_id"), limit=200))
    return False


def asset_for_ai(asset: Any, db: Session | None = None, max_file_chars: int = 2400) -> str:
    """Structured text view of an asset preserving card-type semantics for AI prompts."""
    content = _content_dict(asset)
    kind = asset_format(asset)
    title = getattr(asset, "title", "") or ""
    lines: list[str] = [title] if title else []

    if kind == "text":
        lines.append(content.get("markdown", ""))
    elif kind == "quiz":
        items = content.get("items", [])
        if items:
            lines.append("[Practice Q&A]")
            for item in items:
                q = str(item.get("question", "")).strip()
                a = str(item.get("answer", "")).strip()
                lines.append(f"- Q: {q} | A: {a}" if a else f"- Q: {q}")
    elif kind == "comparison":
        panels = content.get("panels", [])
        ref_idx = content.get("reference_panel")
        if panels:
            lines.append("[Comparison]")
            for idx, panel in enumerate(panels):
                p_title = str(panel.get("title", "")).strip() or f"Column {idx + 1}"
                ref_tag = " [Reference]" if ref_idx == idx else ""
                lines.append(f"- Column: {p_title}{ref_tag}")
                for detail in panel.get("details", []):
                    d = str(detail).strip()
                    if d:
                        lines.append(f"  * {d}")
    elif kind == "flashcard":
        cards = content.get("cards", [])
        if cards:
            lines.append("[Flashcards]")
            for card in cards:
                front = str(card.get("front", "")).strip()
                back = str(card.get("back", "")).strip()
                lines.append(f"- Front: {front} | Back: {back}" if back else f"- Front: {front}")
    elif kind == "image":
        img_type = content.get("image_type")
        lines.append(f"[Image / OCR ({img_type})]" if img_type else "[Image / OCR]")
        if content.get("ocr_text"):
            lines.append(str(content.get("ocr_text", "")))
        for dline in content.get("diagram_lines", []):
            if str(dline).strip():
                lines.append(f"- {str(dline).strip()}")
    elif kind == "video":
        lines.append("[Video]")
        if content.get("url"):
            lines.append(f"URL: {content.get('url')}")
    elif kind == "links":
        links = content.get("links", [])
        if links:
            lines.append("[Links]")
            for link in links:
                l_title = str(link.get("title", "")).strip()
                l_url = str(link.get("url", "")).strip()
                lines.append(f"- {l_title}: {l_url}".strip(": "))
    elif kind == "file":
        lines.append("[Attached File]")
        if content.get("filename"):
            lines.append(f"Filename: {content.get('filename')}")
        if content.get("description"):
            lines.append(f"Description: {content.get('description')}")
        file_body = _file_chunks_text(db, content.get("file_id"), limit=max_file_chars)
        if file_body:
            lines.append(f"Content:\n{file_body}")
    return "\n".join(line for line in lines if line and line.strip()).strip()


# --- Access ------------------------------------------------------------------------------------


def get_asset_for(
    db: Session, user: UserRow, asset_id: int, need: str = "view", include_deleted: bool = False
) -> AssetRow:
    """The asset if `user` may `need` its Book (seam S2), else 404 (AGENTS.md 5.2)."""
    asset = db.get(AssetRow, asset_id)
    if asset is None or (asset.deleted_at is not None and not include_deleted):
        raise AppError("NOT_FOUND", "Asset not found", 404)
    try:
        get_book_for(db, user, asset.book_id, need)  # type: ignore[arg-type]
    except AppError:
        raise AppError("NOT_FOUND", "Asset not found", 404) from None
    return asset


# --- Versions, measurement, stars --------------------------------------------------------------


def _content(data: Any) -> dict:
    return data.model_dump(mode="json") if hasattr(data, "model_dump") else data


def _save_version(db: Session, asset: AssetRow, changed_by: ChangedBy, user_id: int | None) -> None:
    """Keep the version and index the new text for search (A19)."""
    from src.retrieval.assets import index_asset

    index_asset(db, asset)
    db.add(
        AssetVersionRow(
            asset_id=asset.id,
            version=asset.version,
            title=asset.title,
            content=asset.content,
            changed_by=changed_by.value,
            changed_by_user_id=user_id,
        )
    )


def _measure_and_reward(
    db: Session,
    user: UserRow,
    asset: AssetRow,
    created: bool,
    changed_by: ChangedBy = ChangedBy.user,
    seconds: float | None = None,
) -> None:
    """Re-measure after every change (A01, S4) and give stars for the work (A15, S8). Stars for
    creating go only to the creator; stars are never taken back (Star note)."""
    before = asset.measure
    result = measuring.measure_asset(db, asset, changed_by, seconds)
    asset.measure = result.model_dump(mode="json")
    made_by_app = asset.created_by in _APP_MADE
    if asset.user_id == user.id and not (created and made_by_app):
        action = StarAction.asset_created if created else StarAction.asset_grown
        stars.award(db, user, action, {"asset_id": asset.id, "before": before})


# Assets the app writes on its own (a wrong-answers card after an exam, a quiz game, a lecture's
# gap filler) earn no creation stars: the student did not make them (B15, 2026-12-13).
_APP_MADE = {AssetOrigin.exam.value, AssetOrigin.quiz_game.value, AssetOrigin.lecture.value}


# --- Seam S3: create ---------------------------------------------------------------------------


def create_asset(
    db: Session,
    user: UserRow,
    book_id: int,
    data: AssetCreate,
    created_by: AssetOrigin | str = AssetOrigin.user,
    source: AssetSourceRef | None = None,
    changed_by: ChangedBy | str = ChangedBy.user,
    commit: bool = True,
) -> AssetRow:
    """Create an asset in a Book the student may edit (seam S3). `protected=None` takes the
    Book's "AI may not edit" default. Saves version 1, measures it, rewards it."""
    book = get_book_for(db, user, book_id, "edit")
    asset = AssetRow(
        book_id=book.id,
        user_id=user.id,
        format=data.content.format,
        title=data.title,
        content=_content(data.content),
        created_by=AssetOrigin(created_by).value,
        protected=book.protected_default if data.protected is None else data.protected,
        source=source.model_dump(mode="json") if source else None,
        user_rating=data.user_rating.model_dump() if data.user_rating else None,
        schedule=data.schedule,
    )
    db.add(asset)
    db.flush()
    _save_version(db, asset, ChangedBy(changed_by), user.id)
    _measure_and_reward(db, user, asset, True, ChangedBy(changed_by), seconds=data.editing_seconds)
    if commit:
        organize.place_new(db, asset)  # A02: its arrows and a place next to its neighbour
        db.commit()
        follow_plan(db, user, book, asset)
    return asset


# --- List, edit, trash -------------------------------------------------------------------------


def list_assets(db: Session, user: UserRow, book_id: int, trash: bool = False) -> list[AssetRow]:
    """The Book's assets (or its trash), oldest first."""
    get_book_for(db, user, book_id)
    query = select(AssetRow).where(AssetRow.book_id == book_id)
    if trash:
        query = query.where(AssetRow.deleted_at.is_not(None))
    else:
        query = query.where(AssetRow.deleted_at.is_(None))
    return list(db.scalars(query.order_by(AssetRow.created_at, AssetRow.id)))


def update_asset(
    db: Session,
    user: UserRow,
    asset_id: int,
    body: AssetUpdate,
    changed_by: ChangedBy = ChangedBy.user,
) -> AssetRow:
    """Edit an asset; a change of title or content saves a new version (Asset note). The format
    cannot change (make a new asset instead)."""
    asset = get_asset_for(db, user, asset_id, "edit")
    changes = body.model_dump(exclude_unset=True, exclude={"editing_seconds"})
    if "content" in changes and body.content is not None:
        if body.content.format != asset.format:
            raise AppError("VALIDATION_ERROR", "An asset cannot change its format", 422)
        changes["content"] = _content(body.content)
    if "user_rating" in changes and body.user_rating is not None:
        changes["user_rating"] = body.user_rating.model_dump()
    new_version = any(
        field in changes and changes[field] != getattr(asset, field)
        for field in ("title", "content")
    )
    new_content = "content" in changes and changes["content"] != asset.content
    planned = _planned(asset)
    for field, value in changes.items():
        setattr(asset, field, value)
    if new_version:
        asset.version += 1
        _save_version(db, asset, changed_by, user.id)
        db.flush()
    if new_content:  # a new title changes nothing to learn (A01 "When it runs")
        _measure_and_reward(db, user, asset, False, changed_by, body.editing_seconds)
    elif "user_rating" in changes:
        measuring.blend_again(db, asset)
    db.commit()
    if _planned(asset) != planned:
        follow_plan(db, user, db.get(BookRow, asset.book_id), asset)
    return asset


def _planned(asset: AssetRow) -> tuple:
    """What the planner reads of an asset (seam S5)."""
    measure = asset.measure or {}
    return asset.schedule, asset.done, measure.get("completion_minutes"), measure.get("complexity")


def trash_asset(db: Session, user: UserRow, asset_id: int) -> None:
    """Move an asset to the trash (the student deletes by hand; stars stay)."""
    asset = get_asset_for(db, user, asset_id, "edit")
    asset.deleted_at = utcnow()
    db.commit()
    follow_plan(db, user, db.get(BookRow, asset.book_id), asset)


def restore_asset(db: Session, user: UserRow, asset_id: int) -> AssetRow:
    """Take an asset out of the trash (idempotent)."""
    asset = get_asset_for(db, user, asset_id, "edit", include_deleted=True)
    asset.deleted_at = None
    db.commit()
    follow_plan(db, user, db.get(BookRow, asset.book_id), asset)
    return asset


# --- Versions ----------------------------------------------------------------------------------


def list_versions(db: Session, user: UserRow, asset_id: int) -> list[AssetVersionRow]:
    """Every saved version of an asset, newest first."""
    get_asset_for(db, user, asset_id)
    query = select(AssetVersionRow).where(AssetVersionRow.asset_id == asset_id)
    return list(db.scalars(query.order_by(AssetVersionRow.version.desc())))


def restore_version(db: Session, user: UserRow, asset_id: int, version: int) -> AssetRow:
    """Bring back an older version; the restore itself is saved as a new version."""
    asset = get_asset_for(db, user, asset_id, "edit")
    old = db.scalar(
        select(AssetVersionRow).where(
            AssetVersionRow.asset_id == asset_id, AssetVersionRow.version == version
        )
    )
    if old is None:
        raise AppError("NOT_FOUND", "Version not found", 404)
    asset.title, asset.content = old.title, old.content
    asset.version += 1
    _save_version(db, asset, ChangedBy.user, user.id)
    _measure_and_reward(db, user, asset, created=False)
    db.commit()
    follow_plan(db, user, db.get(BookRow, asset.book_id), asset)
    return asset


@jobs.register("assets.purge_versions", every=timedelta(hours=6))
def purge_versions(db: Session, user: UserRow, now: datetime) -> None:
    """Drop versions older than 30 days, always keeping each asset's latest one (Asset note)."""
    cutoff = now - timedelta(days=VERSION_DAYS)
    book_ids = select(BookRow.id).where(BookRow.user_id == user.id)
    asset_ids = select(AssetRow.id).where(AssetRow.book_id.in_(book_ids))
    latest = (
        select(func.max(AssetVersionRow.version))
        .where(AssetVersionRow.asset_id == AssetRow.id)
        .correlate(AssetRow)
        .scalar_subquery()
    )
    old = db.scalars(
        select(AssetVersionRow.id)
        .join(AssetRow, AssetRow.id == AssetVersionRow.asset_id)
        .where(
            AssetVersionRow.asset_id.in_(asset_ids),
            AssetVersionRow.created_at < cutoff,
            AssetVersionRow.version < latest,
        )
    ).all()
    if old:
        db.execute(delete(AssetVersionRow).where(AssetVersionRow.id.in_(old)))
        db.commit()


# --- Arrows ------------------------------------------------------------------------------------


def create_link(db: Session, user: UserRow, book_id: int, body: AssetLinkCreate) -> AssetLinkRow:
    """Draw an arrow between two assets of the same Book (idempotent per from, to, kind)."""
    get_book_for(db, user, book_id, "edit")
    for asset_id in (body.from_asset_id, body.to_asset_id):
        asset = db.get(AssetRow, asset_id)
        if asset is None or asset.book_id != book_id or asset.deleted_at is not None:
            raise AppError("NOT_FOUND", "Asset not found in this Book", 404)
    existing = db.scalar(
        select(AssetLinkRow).where(
            AssetLinkRow.from_asset_id == body.from_asset_id,
            AssetLinkRow.to_asset_id == body.to_asset_id,
            AssetLinkRow.kind == body.kind.value,
        )
    )
    if existing is not None:
        existing.label = body.label
        db.commit()
        return existing
    link = AssetLinkRow(book_id=book_id, by=ChangedBy.user.value, confidence=1, **body.model_dump())
    db.add(link)
    db.commit()
    return link


def list_links(db: Session, user: UserRow, book_id: int) -> list[AssetLinkRow]:
    """The Book's arrows (arrows to trashed assets are left out)."""
    get_book_for(db, user, book_id)
    live = select(AssetRow.id).where(AssetRow.book_id == book_id, AssetRow.deleted_at.is_(None))
    query = select(AssetLinkRow).where(
        AssetLinkRow.book_id == book_id,
        AssetLinkRow.from_asset_id.in_(live),
        AssetLinkRow.to_asset_id.in_(live),
    )
    return list(db.scalars(query.order_by(AssetLinkRow.id)))


def delete_link(db: Session, user: UserRow, link_id: int) -> None:
    """Remove an arrow (the student may delete arrows the algorithm added, A02)."""
    link = db.get(AssetLinkRow, link_id)
    if link is None:
        raise AppError("NOT_FOUND", "Arrow not found", 404)
    try:
        get_book_for(db, user, link.book_id, "edit")
    except AppError:
        raise AppError("NOT_FOUND", "Arrow not found", 404) from None
    db.delete(link)
    db.commit()


# --- Copy, AI column, other asset sources -------------------------------------------------------


def copy_asset(db: Session, user: UserRow, asset_id: int, book_id: int) -> AssetRow:
    """Copy an asset into another Book (an asset belongs to one Book only)."""
    original = get_asset_for(db, user, asset_id)
    data = AssetCreate(title=original.title, content=original.content, protected=original.protected)
    source = AssetSourceRef(**(original.source or {}))
    copy = create_asset(db, user, book_id, data, AssetOrigin(original.created_by), source)
    return copy


def accept_note(db: Session, user: UserRow, asset_id: int, note_id: str) -> AssetRow:
    """The AI column's "accept" button: the note moves into the content as a new version.
    Only Text boxes take free text; other formats keep the note where it is."""
    asset = get_asset_for(db, user, asset_id, "edit")
    notes = [AiNote.model_validate(n) for n in (asset.ai_notes or [])]
    note = next((n for n in notes if n.id == note_id), None)
    if note is None:
        raise AppError("NOT_FOUND", "Note not found", 404)
    if asset.format != "text":
        raise AppError("VALIDATION_ERROR", "Only a Text box can take an AI note", 422)
    if not note.accepted:
        markdown = (asset.content or {}).get("markdown", "").rstrip()
        asset.content = {"format": "text", "markdown": f"{markdown}\n\n{note.text}".strip()}
        note.accepted = True
        asset.ai_notes = [n.model_dump(mode="json") for n in notes]
        asset.version += 1
        _save_version(db, asset, ChangedBy.ai, user.id)
        _measure_and_reward(db, user, asset, False, ChangedBy.ai)
        db.commit()
        follow_plan(db, user, db.get(BookRow, asset.book_id), asset)
    return asset


def session_note(db: Session, user: UserRow, session_id: int, text: str) -> AssetRow:
    """ "Session note" after a mission: a Text box with what was studied, when, and the note, in
    the mission's Book (or its task's linked Book). Only when the student presses it."""
    session = db.get(StudySessionRow, session_id)
    plan = db.get(StudyPlanRow, session.plan_id) if session else None
    if session is None or plan is None or plan.user_id != user.id:
        raise AppError("NOT_FOUND", "Session not found", 404)
    book_id = session.book_id
    title = "Session note"
    if session.task_id is not None:
        task = db.get(TaskRow, session.task_id)
        if task is not None:
            book_id = book_id or task.book_id
            title = f"Session note: {task.title}"
    if book_id is None:
        raise AppError("VALIDATION_ERROR", "This mission has no Book to save the note in", 422)
    when = f"{session.on_date.isoformat()} {session.start.strftime('%H:%M')}–"
    when += session.end.strftime("%H:%M")
    markdown = f"**{when}**\n\n{text}".strip()
    data = AssetCreate(title=title[:200], content={"format": "text", "markdown": markdown})
    return create_asset(
        db, user, book_id, data, AssetOrigin.schedule, AssetSourceRef(session_id=session.id)
    )


def link_asset(db: Session, user: UserRow, book_id: int, body: LinkAssetCreate) -> AssetRow:
    """Pasting a web link makes a Links asset (answer sheet #11)."""
    title = body.title or body.url
    data = AssetCreate(
        title=title[:200],
        content={"format": "links", "links": [{"url": body.url, "title": body.title}]},
    )
    return create_asset(db, user, book_id, data, AssetOrigin.web_link, AssetSourceRef(url=body.url))


def parse_cards(text: str) -> list[dict[str, str]]:
    """Term / definition pairs from an Anki or Quizlet export: tab, semicolon or comma between
    them, one pair per line; lines without a definition are skipped."""
    sample = text[:2000]
    delimiter = "\t" if "\t" in sample else (";" if sample.count(";") > sample.count(",") else ",")
    cards = []
    for row in csv.reader(io.StringIO(text), delimiter=delimiter):
        if len(row) < 2:
            continue
        front, back = row[0].strip(), delimiter.join(row[1:]).strip()
        if front and back and not front.startswith("#"):
            cards.append({"front": front[:1000], "back": back[:5000]})
    return cards


def import_csv(db: Session, user: UserRow, book_id: int, body: CsvImport) -> AssetRow:
    """Anki / Quizlet export → one flash-card asset (answer sheet #11)."""
    cards = parse_cards(body.text)
    if not cards:
        raise AppError("VALIDATION_ERROR", "No term and definition pairs found", 422)
    if len(cards) > MAX_CSV_CARDS:
        raise AppError("VALIDATION_ERROR", f"At most {MAX_CSV_CARDS} cards per import", 422)
    data = AssetCreate(title=body.title, content={"format": "flashcard", "cards": cards})
    return create_asset(db, user, book_id, data, AssetOrigin.import_)


EXPAND_MAX_CHARS = 6000
EXPAND_TIMEOUT_FLOOR_S = 90.0


def expand_asset(db: Session, user: UserRow, asset_id: int) -> AssetRow:
    """Expand a thin note or slide into a new AI study note card, keeping the original intact."""
    from src.ai.llm import LLMError, load_prompt
    from src.ai.mode import ai_available
    from src.lecture.service import _llm, _strip_fence
    from src.safeguards.source_tag import source_tag

    asset = get_asset_for(db, user, asset_id, "edit")
    if not ai_available(user):
        raise AppError(
            "AI_UNAVAILABLE",
            "AI is turned off. Please enable AI in Settings to expand this note.",
            503,
            {"reason": "disabled"},
        )
    content = asset.content or {}
    if asset.format == "text":
        raw_text = str(content.get("markdown") or "").strip()
    elif asset.format == "image":
        raw_text = str(content.get("ocr_text") or "").strip()
    else:
        raw_text = asset_text(asset).strip()
    if not raw_text:
        raise AppError(
            "VALIDATION_ERROR",
            "This note has no text to expand yet (run OCR first if it is an image).",
            422,
        )
    book = db.get(BookRow, asset.book_id)
    header = [
        f"Book: {book.name if book else 'Study Book'}",
        f"Note title: {asset.title}",
        f"Student level: {getattr(user, 'learner_level', None) or 'university'}",
        f"Student language: {user.language or 'en'}",
    ]
    prompt_body = (
        "\n".join(header)
        + "\n\n"
        + source_tag(raw_text[:EXPAND_MAX_CHARS], id=asset.id, file=asset.title, page=1)
    )
    client = _llm(db, user, hard=True)
    if getattr(client, "timeout_s", None) is not None and client.timeout_s < EXPAND_TIMEOUT_FLOOR_S:
        client.timeout_s = EXPAND_TIMEOUT_FLOOR_S
    try:
        raw = client.generate_text(load_prompt("expand_asset"), prompt_body)
    except LLMError as exc:
        raise AppError(
            "AI_UNAVAILABLE",
            "AI timed out or is temporarily busy while expanding this note. Please try again.",
            503,
            {"reason": "error", "detail": str(exc)[:180]},
        ) from exc

    expanded_md = _strip_fence(raw)[:40_000]
    if not expanded_md:
        raise AppError(
            "AI_UNAVAILABLE",
            "AI returned an empty note. Please try again.",
            503,
            {"reason": "error"},
        )

    title = f"[AI] {asset.title}".strip()[:200]
    order = ((asset.source or {}).get("order") or 0) + 1
    expanded = create_asset(
        db,
        user,
        asset.book_id,
        AssetCreate(title=title, content={"format": "text", "markdown": expanded_md}),
        created_by=AssetOrigin.ai_chat,
        source=AssetSourceRef(order=order),
        changed_by=ChangedBy.ai,
        commit=False,
    )
    organize.place_new(db, expanded)
    existing_link = db.scalar(
        select(AssetLinkRow).where(
            AssetLinkRow.from_asset_id == asset.id,
            AssetLinkRow.to_asset_id == expanded.id,
            AssetLinkRow.kind == LinkKind.related.value,
        )
    )
    if existing_link is None:
        db.add(
            AssetLinkRow(
                book_id=asset.book_id,
                from_asset_id=asset.id,
                to_asset_id=expanded.id,
                kind=LinkKind.related.value,
                label="expands",
                by=ChangedBy.ai.value,
                confidence=1.0,
            )
        )
    db.commit()
    if book is not None:
        follow_plan(db, user, book, expanded)
    return expanded
