"""2-step AI document-to-whiteboard chapter builder (v2.23).

Step 1: AI reads a compact numbered outline of the uploaded document/slide deck and groups it into
meaningful chapters (creating skeleton Text cards + sequential prerequisite arrows on the board).
Step 2: Background task writes each chapter's formatted Markdown (reformatting messy PDF/PPTX text
and enriching thin slides with explanations & examples), committing one card at a time.
"""

import logging
import re
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, LLMError, load_prompt
from src.ai.mode import ai_available
from src.books import assets as asset_service
from src.books.convert import markdown_table
from src.books.files import ensure_local
from src.books.service import follow_plan, get_book_for
from src.books.structure import read_structure
from src.core.errors import AppError
from src.db import SessionLocal, utcnow
from src.models.schemas import (
    IMAGE_FILE_TYPES,
    VIDEO_FILE_TYPES,
    AssetCreate,
    AssetOrigin,
    AssetSourceRef,
    BoardPosition,
    BookOutlinePlan,
    BookSupplementBatch,
    ChangedBy,
    FileBlock,
    FileStructure,
    LinkKind,
)
from src.models.tables import AssetLinkRow, AssetRow, BookRow, StoredFileRow, UserRow
from src.safeguards.source_tag import source_tag

_LOG = logging.getLogger(__name__)

OUTLINE_MAX_CHARS = 5000
CHAPTER_MAX_CHARS = 4500
AI_BUILD_TIMEOUT_FLOOR_S = 90.0
STEP2_PAUSE_S = 3.0
MAX_BG_RATE_WAIT_S = 62.0
_WAIT_RE = re.compile(r"try again in\s+(?:(\d+)m)?(\d+(?:\.\d+)?)s", re.I)
PENDING_MARKER = "_Đang biên soạn nội dung chương bằng AI…_"
QUEUED_MARKER = "_Đang chờ đến lượt AI biên soạn (sau khi xong chương trước)…_"
ON_DEMAND_MARKER = (
    "_Chưa biên soạn chi tiết — bấm **Viết nội dung thẻ này bằng AI** khi bạn muốn học chương này._"
)
_PLACEHOLDER_MARKERS = (PENDING_MARKER, QUEUED_MARKER, ON_DEMAND_MARKER)
ERROR_MARKER = (
    "> ⚠️ Không thể biên soạn chương này bằng AI lúc này. "
    "Hãy mở thẻ này và bấm **Tạo lại thẻ này bằng AI**."
)


def _llm(db: Session, user: UserRow) -> LLMClient:
    from src.lecture.service import _llm as lecture_llm
    from src.lecture.service import _raise_timeout_floor

    client = lecture_llm(db, user, hard=True)
    _raise_timeout_floor(client, AI_BUILD_TIMEOUT_FLOOR_S)
    return client


def _bg_wait_seconds(exc: LLMError) -> float | None:
    """Parse Groq 'try again in 1m12s / 24.5s' wait duration for background retries."""
    msg = str(exc)
    m = _WAIT_RE.search(msg)
    if m:
        mins = int(m.group(1) or 0)
        secs = float(m.group(2))
        total = mins * 60.0 + secs + 1.0
        return total if total <= MAX_BG_RATE_WAIT_S else None
    if "429" in msg or "rate limit" in msg.lower():
        return 20.0
    return None


def _block_text(block: FileBlock) -> str:
    if block.kind == "table" and block.rows:
        return markdown_table(block.rows)
    if block.kind == "code" and block.text:
        return f"```\n{block.text.strip()}\n```"
    if block.kind == "heading" and block.text:
        level = max(1, min(4, block.level or 2))
        return f"{'#' * level} {block.text.strip()}"
    return (block.text or "").strip()


def _outline_text(structure: FileStructure) -> str:
    """Compact numbered list of blocks `[i] (p.N) excerpt` fitting within OUTLINE_MAX_CHARS."""
    blocks = structure.blocks
    if not blocks:
        return ""
    per_block = max(60, min(220, OUTLINE_MAX_CHARS // max(1, len(blocks))))
    lines: list[str] = []
    used = 0
    for idx, blk in enumerate(blocks):
        snippet = " ".join(_block_text(blk).split())[:per_block]
        if not snippet:
            continue
        tag = f"H{blk.level}" if blk.kind == "heading" else blk.kind
        line = f"[{idx}] (p.{blk.page}, {tag}) {snippet}"
        if used + len(line) + 1 > OUTLINE_MAX_CHARS:
            break
        lines.append(line)
        used += len(line) + 1
    return "\n".join(lines)


def _normalize_chapters(
    plan: BookOutlinePlan, total_blocks: int, fallback_title: str
) -> list[tuple[str, int, int, bool, str]]:
    """Sanitize AI chapter spans into ordered, valid [start, end] ranges."""
    if total_blocks <= 0:
        return [(fallback_title[:200], 0, 0, True, "")]
    last = total_blocks - 1
    raw = sorted(plan.chapters, key=lambda c: (c.start_block, c.end_block))
    out: list[tuple[str, int, int, bool, str]] = []
    cursor = 0
    for idx, ch in enumerate(raw):
        start = max(cursor, min(ch.start_block, last))
        end = max(start, min(ch.end_block, last))
        if idx == len(raw) - 1:
            end = last
        title = ch.title.strip()[:200] or f"Chương {idx + 1}"
        out.append((title, start, end, bool(ch.is_thin_slide), (ch.summary or "").strip()[:300]))
        cursor = end + 1
        if cursor > last:
            break
    if not out:
        return [(fallback_title[:200], 0, last, True, "")]
    if out[-1][2] < last:
        t, s, _, thin, summ = out[-1]
        out[-1] = (t, s, last, thin, summ)
    return out


def _blocks_text(blocks: list[FileBlock]) -> tuple[str, list[int]]:
    parts = [txt for b in blocks if (txt := _block_text(b))]
    pages = sorted({b.page for b in blocks if b.page})
    return "\n\n".join(parts), pages


def create_chapter_skeletons(
    db: Session,
    user: UserRow,
    book: BookRow,
    stored_file: StoredFileRow,
    structure: FileStructure,
) -> tuple[list[AssetRow], list[tuple[int, str, bool]]]:
    """Step 1: AI groups blocks into chapters, creates skeleton Text cards + sequential arrows.

    Does NOT commit; caller commits and schedules `fill_chapters_background`.
    Raises `LLMError` if AI fails.
    """
    outline_str = _outline_text(structure)
    if not outline_str:
        return [], []

    header = [
        f"File: {stored_file.name} ({stored_file.file_type}, {structure.page_count} page(s))",
        f"Total blocks: {len(structure.blocks)} (indices 0..{len(structure.blocks) - 1})",
        f"Student level: {getattr(user, 'learner_level', None) or 'university'}",
        f"Student language: {user.language or 'en'}",
    ]
    prompt_body = (
        "\n".join(header)
        + "\n\n"
        + source_tag(outline_str, id=stored_file.id, file=stored_file.name, page=1)
    )
    plan = _llm(db, user).generate_json(load_prompt("book_outline"), prompt_body, BookOutlinePlan)
    chapters = _normalize_chapters(plan, len(structure.blocks), book.name)

    created: list[AssetRow] = []
    jobs_data: list[tuple[int, str, bool]] = []
    is_slide_file = stored_file.file_type == "pptx"

    board = dict(book.board or {})
    positions = dict(board.get("positions") or {})

    for idx, (title, start, end, is_thin, summary) in enumerate(chapters):
        span_blocks = structure.blocks[start : end + 1]
        raw_text, pages = _blocks_text(span_blocks)
        if not raw_text.strip():
            raw_text = summary or title
        # Heuristic: pptx or very terse chapter (< 120 words) is treated as thin slide
        thin_flag = is_thin or is_slide_file or len(raw_text.split()) < 120
        # Chapter 1 starts immediately; remaining chapters queue sequentially (one by one)
        marker = PENDING_MARKER if idx == 0 else QUEUED_MARKER
        placeholder_md = f"{summary}\n\n{marker}" if summary else marker
        src_ref = AssetSourceRef(
            file_id=stored_file.id,
            pages=pages or [1],
            order=idx,
            headings=[summary] if summary else [],
            confidence=0.95,
        )
        card = asset_service.create_asset(
            db,
            user,
            book.id,
            AssetCreate(title=title, content={"format": "text", "markdown": placeholder_md}),
            created_by=AssetOrigin.ai_chat,
            source=src_ref,
            changed_by=ChangedBy.ai,
            commit=False,
        )
        positions[str(card.id)] = BoardPosition(
            x=40.0 + (idx % 3) * 320.0,
            y=40.0 + (idx // 3) * 230.0,
            w=240.0,
            h=160.0,
        ).model_dump()
        created.append(card)
        jobs_data.append((card.id, raw_text[:CHAPTER_MAX_CHARS], thin_flag))

    board["positions"] = positions
    book.board = board

    for prev_card, next_card in zip(created, created[1:], strict=False):
        db.add(
            AssetLinkRow(
                book_id=book.id,
                from_asset_id=prev_card.id,
                to_asset_id=next_card.id,
                kind=LinkKind.prerequisite.value,
                label="next",
                by=ChangedBy.ai.value,
                confidence=1.0,
            )
        )
    db.flush()
    return created, jobs_data


def _strip_placeholders(markdown: str) -> str:
    text = markdown or ""
    for marker in (*_PLACEHOLDER_MARKERS, ERROR_MARKER):
        text = text.replace(marker, "")
    return text.strip()


def _has_placeholder(markdown: str) -> bool:
    return any(marker in (markdown or "") for marker in _PLACEHOLDER_MARKERS)


def _call_chapter_llm(
    client: LLMClient,
    book_name: str,
    asset_id: int,
    asset_title: str,
    first_page: int,
    learner_level: str,
    language: str,
    raw_text: str,
    is_thin_slide: bool,
) -> str:
    """Invoke LLM to format & enrich one chapter's text into clean Markdown (no DB session held)."""
    from src.lecture.service import _strip_fence

    header = [
        f"Book: {book_name}",
        f"Chapter title: {asset_title}",
        f"thin_slide: {'true' if is_thin_slide else 'false'}",
        f"Student level: {learner_level}",
        f"Student language: {language}",
    ]
    prompt_body = (
        "\n".join(header)
        + "\n\n"
        + source_tag(
            raw_text[:CHAPTER_MAX_CHARS],
            id=asset_id,
            file=asset_title,
            page=first_page,
        )
    )
    raw = client.generate_text(load_prompt("book_chapter"), prompt_body)
    text = _strip_fence(raw)[:40_000]
    if not text:
        raise LLMError("LLM_BAD_OUTPUT", "AI returned empty chapter content")
    return text


def _write_chapter_markdown(
    db: Session,
    user: UserRow,
    book: BookRow,
    asset: AssetRow,
    raw_text: str,
    is_thin_slide: bool,
) -> str:
    """Step 2 helper: format & enrich one chapter's extracted text into clean Markdown."""
    pages = (asset.source or {}).get("pages") or [1]
    return _call_chapter_llm(
        _llm(db, user),
        book.name,
        asset.id,
        asset.title,
        int(pages[0]) if pages else 1,
        getattr(user, "learner_level", None) or "university",
        user.language or "en",
        raw_text,
        is_thin_slide,
    )


def _apply_markdown(db: Session, user: UserRow, asset: AssetRow, markdown: str) -> None:
    asset.content = {"format": "text", "markdown": markdown}
    asset.version += 1
    asset_service._save_version(db, asset, ChangedBy.ai, user.id)
    asset_service._measure_and_reward(db, user, asset, False, ChangedBy.ai)


def fill_chapters_background(
    user_id: int, book_id: int, jobs_data: list[tuple[int, str, bool]]
) -> None:
    """Background Step 2: write formatted/enriched Markdown sequentially, one chapter at a time."""
    for idx, (asset_id, raw_text, is_thin_slide) in enumerate(jobs_data):
        provider_name = ""
        try:
            # Phase 1: short DB read + mark this chapter as actively writing (release DB before LLM)
            with SessionLocal() as db:
                user = db.get(UserRow, user_id)
                book = db.get(BookRow, book_id)
                asset = db.get(AssetRow, asset_id)
                if (
                    user is None
                    or book is None
                    or asset is None
                    or asset.deleted_at is not None
                    or not ai_available(user)
                ):
                    continue
                current_md = str((asset.content or {}).get("markdown") or "")
                if not _has_placeholder(current_md):
                    # Student already edited or manually generated this chapter; don't overwrite
                    continue
                if PENDING_MARKER not in current_md:
                    base = _strip_placeholders(current_md)
                    next_placeholder = f"{base}\n\n{PENDING_MARKER}" if base else PENDING_MARKER
                    asset.content = {"format": "text", "markdown": next_placeholder}
                    db.commit()
                book_name = book.name
                asset_title = asset.title
                pages = (asset.source or {}).get("pages") or [1]
                first_page = int(pages[0]) if pages else 1
                learner_level = getattr(user, "learner_level", None) or "university"
                language = user.language or "en"
                client = _llm(db, user)
                provider_name = getattr(client, "name", "")

            # Phase 2: call LLM outside any DB transaction
            md: str | None = None
            err_detail: str | None = None
            try:
                md = _call_chapter_llm(
                    client,
                    book_name,
                    asset_id,
                    asset_title,
                    first_page,
                    learner_level,
                    language,
                    raw_text,
                    is_thin_slide,
                )
            except LLMError as exc:
                wait_s = _bg_wait_seconds(exc) if provider_name != "stub" else None
                if wait_s is not None:
                    _LOG.info(
                        "Step 2 rate-limited for asset %s; waiting %.1fs to retry",
                        asset_id,
                        wait_s,
                    )
                    time.sleep(wait_s)
                    try:
                        md = _call_chapter_llm(
                            client,
                            book_name,
                            asset_id,
                            asset_title,
                            first_page,
                            learner_level,
                            language,
                            raw_text,
                            is_thin_slide,
                        )
                    except LLMError as exc2:
                        _LOG.warning("Step 2 AI retry failed for asset %s: %s", asset_id, exc2)
                        err_detail = str(exc2)[:160]
                else:
                    _LOG.warning("Step 2 AI failed for asset %s: %s", asset_id, exc)
                    err_detail = str(exc)[:160]

            # Phase 3: short DB write, guarding against concurrent manual edit/rewrite
            with SessionLocal() as db:
                user = db.get(UserRow, user_id)
                asset = db.get(AssetRow, asset_id)
                if user is None or asset is None or asset.deleted_at is not None:
                    continue
                latest_md = str((asset.content or {}).get("markdown") or "")
                if not _has_placeholder(latest_md):
                    continue
                if md is None:
                    base = _strip_placeholders(latest_md)
                    md = f"{base}\n\n{ERROR_MARKER}\n\n`{err_detail or 'AI error'}`".strip()
                _apply_markdown(db, user, asset, md)
                db.commit()
        except Exception:
            _LOG.exception("Unexpected error in fill_chapters_background for asset %s", asset_id)
        if idx + 1 < len(jobs_data) and provider_name != "stub":
            time.sleep(STEP2_PAUSE_S)


def rebuild_book_from_files(
    db: Session, user: UserRow, book_id: int
) -> tuple[list[AssetRow], list[tuple[int, str, bool]]]:
    """Build or rebuild a Book's whiteboard chapters from its stored document file using AI."""
    book = get_book_for(db, user, book_id, "edit")
    if not ai_available(user):
        raise AppError(
            "AI_UNAVAILABLE",
            "AI is turned off. Please enable AI in Settings to build this whiteboard.",
            503,
            {"reason": "disabled"},
        )
    stored = db.scalars(
        select(StoredFileRow)
        .where(
            StoredFileRow.book_id == book.id,
            StoredFileRow.file_type.notin_([*IMAGE_FILE_TYPES, *VIDEO_FILE_TYPES]),
        )
        .order_by(StoredFileRow.id.desc())
    ).first()
    stored_path = ensure_local(stored.storage_path) if stored is not None else None
    if stored is None or stored_path is None or not stored_path.is_file():
        raise AppError(
            "VALIDATION_ERROR",
            "This Book has no uploaded document file to build from.",
            422,
        )
    try:
        structure, _ = read_structure(stored_path, stored.file_type)
    except Exception as exc:
        raise AppError(
            "VALIDATION_ERROR",
            "The stored file could not be read.",
            422,
        ) from exc
    if not structure.blocks:
        raise AppError("VALIDATION_ERROR", "No readable text found in the uploaded file.", 422)

    # Soft-trash existing unprotected assets so they stay recoverable in Trash (30 days)
    existing = db.scalars(
        select(AssetRow).where(
            AssetRow.book_id == book.id,
            AssetRow.deleted_at.is_(None),
            AssetRow.protected.is_(False),
        )
    ).all()
    now = utcnow()
    for old in existing:
        old.deleted_at = now
    db.flush()

    try:
        created, jobs_data = create_chapter_skeletons(db, user, book, stored, structure)
    except LLMError as exc:
        db.rollback()
        raise AppError(
            "AI_UNAVAILABLE",
            "AI timed out or is temporarily busy while planning chapters. Please try again.",
            503,
            {"reason": "error", "detail": str(exc)[:180]},
        ) from exc

    db.commit()
    follow_plan(db, user, book)
    return created, jobs_data


def rewrite_asset_with_ai(db: Session, user: UserRow, asset_id: int) -> AssetRow:
    """Re-run Step 2 AI formatting & enrichment for one chapter card (e.g. after a failure)."""
    asset = asset_service.get_asset_for(db, user, asset_id, "edit")
    if not ai_available(user):
        raise AppError(
            "AI_UNAVAILABLE",
            "AI is turned off. Please enable AI in Settings to rewrite this card.",
            503,
            {"reason": "disabled"},
        )
    book = db.get(BookRow, asset.book_id)
    if book is None:
        raise AppError("NOT_FOUND", "Book not found", 404)

    raw_text = ""
    is_thin_slide = False
    src = asset.source or {}
    file_id = src.get("file_id")
    pages = set(src.get("pages") or [])
    if file_id:
        stored = db.get(StoredFileRow, int(file_id))
        stored_path = ensure_local(stored.storage_path) if stored is not None else None
        if stored is not None and stored_path is not None and stored_path.is_file():
            try:
                structure, _ = read_structure(stored_path, stored.file_type)
                matched = [b for b in structure.blocks if not pages or b.page in pages]
                raw_text, _ = _blocks_text(matched or structure.blocks)
                is_thin_slide = stored.file_type == "pptx" or len(raw_text.split()) < 120
            except Exception:
                raw_text = ""

    if not raw_text.strip():
        cur = str((asset.content or {}).get("markdown") or "")
        cleaned = _strip_placeholders(cur)
        raw_text = cleaned or asset.title
        is_thin_slide = True

    try:
        md = _write_chapter_markdown(db, user, book, asset, raw_text, is_thin_slide)
    except LLMError as exc:
        raise AppError(
            "AI_UNAVAILABLE",
            "AI timed out or is temporarily busy while rewriting this card. Please try again.",
            503,
            {"reason": "error", "detail": str(exc)[:180]},
        ) from exc

    _apply_markdown(db, user, asset, md)
    db.commit()
    follow_plan(db, user, book, asset)
    return asset


def supplement_book_with_ai(
    db: Session,
    user: UserRow,
    book_id: int,
    instruction: str = "",
) -> list[AssetRow]:
    """Generate complementary whiteboard cards without overwriting existing cards."""
    book = get_book_for(db, user, book_id, "edit")
    if not ai_available(user):
        raise AppError(
            "AI_UNAVAILABLE",
            "AI is turned off. Please enable AI in Settings to supplement this whiteboard.",
            503,
            {"reason": "disabled"},
        )

    existing_assets = db.scalars(
        select(AssetRow)
        .where(AssetRow.book_id == book.id, AssetRow.deleted_at.is_(None))
        .order_by(AssetRow.id.asc())
    ).all()

    stored = db.scalars(
        select(StoredFileRow)
        .where(
            StoredFileRow.book_id == book.id,
            StoredFileRow.file_type.notin_([*IMAGE_FILE_TYPES, *VIDEO_FILE_TYPES]),
        )
        .order_by(StoredFileRow.id.desc())
    ).first()

    source_text = ""
    stored_path = ensure_local(stored.storage_path) if stored is not None else None
    if stored is not None and stored_path is not None and stored_path.is_file():
        try:
            structure, _ = read_structure(stored_path, stored.file_type)
            if structure.blocks:
                raw_text, _ = _blocks_text(structure.blocks)
                outline = _outline_text(structure)
                source_text = raw_text[:4500]
                if len(raw_text) > 4500 and outline:
                    source_text = f"{outline[:2500]}\n\n{raw_text[:3000]}"
        except Exception:
            source_text = ""

    instr = (instruction or "").strip()
    if not source_text.strip() and not existing_assets and not instr:
        raise AppError(
            "VALIDATION_ERROR",
            "This Book has no uploaded file, existing cards, or prompt for AI to supplement.",
            422,
        )

    existing_lines: list[str] = []
    used_chars = 0
    for a in existing_assets:
        txt = _strip_placeholders(asset_service.asset_text(a)).strip()
        snippet = re.sub(r"\s+", " ", txt)[:500]
        line = f"- [card id={a.id} format={a.format}] {a.title}: {snippet}"
        if used_chars + len(line) > 3800:
            break
        existing_lines.append(line)
        used_chars += len(line)

    existing_xml = (
        "<existing_cards>\n" + "\n".join(existing_lines) + "\n</existing_cards>"
        if existing_lines
        else "<existing_cards>\n(none)\n</existing_cards>"
    )
    source_xml = (
        source_tag(source_text[:5500], id=stored.id, file=stored.name, page=1)
        if stored is not None and source_text.strip()
        else "(no uploaded document file — work from existing whiteboard cards and student prompt)"
    )

    learner_level = getattr(user, "learner_level", None) or "university"
    language = user.language or "en"
    instr_line = instr or "(none — fill important gaps, examples, or practice)"
    prompt_body = (
        f"Book title: {book.name}\n"
        f"Student level: {learner_level}\n"
        f"Preferred language: {language}\n"
        f"Student supplement instruction: {instr_line}\n\n"
        f"{existing_xml}\n\n"
        f"Source document:\n{source_xml}"
    )

    try:
        batch = _llm(db, user).generate_json(
            load_prompt("book_supplement"),
            prompt_body,
            BookSupplementBatch,
        )
    except LLMError as exc:
        raise AppError(
            "AI_UNAVAILABLE",
            "AI timed out or is temporarily busy while supplementing this whiteboard.",
            503,
            {"reason": "error", "detail": str(exc)[:180]},
        ) from exc

    board = dict(book.board or {})
    positions = dict(board.get("positions") or {})
    active_ids = {str(a.id) for a in existing_assets}
    max_bottom = 0.0
    for aid_str in active_ids:
        pos = positions.get(aid_str)
        if isinstance(pos, dict):
            max_bottom = max(
                max_bottom,
                float(pos.get("y", 40.0)) + float(pos.get("h", 160.0)),
            )
    if existing_assets and max_bottom == 0.0:
        max_bottom = 40.0 + ((len(existing_assets) + 2) // 3) * 230.0 - 40.0
    start_y = 40.0 if max_bottom == 0.0 else max_bottom + 40.0

    src_ref = (
        AssetSourceRef(file_id=stored.id, pages=[1], order=len(existing_assets), confidence=0.9)
        if stored is not None
        else None
    )

    created: list[AssetRow] = []
    for idx, item in enumerate(batch.cards):
        if item.format == "flashcard" and item.cards:
            content: dict = {"format": "flashcard", "cards": [c.model_dump() for c in item.cards]}
        elif item.format == "quiz" and item.items:
            content = {"format": "quiz", "items": [q.model_dump() for q in item.items]}
        else:
            md = item.markdown.strip()
            if not md and item.cards:
                md = "\n\n".join(f"**{c.front}**\n{c.back}" for c in item.cards)
            elif not md and item.items:
                md = "\n\n".join(f"**{q.question}**\n{q.answer}" for q in item.items)
            content = {"format": "text", "markdown": md or f"## {item.title}"}

        card = asset_service.create_asset(
            db,
            user,
            book.id,
            AssetCreate(title=item.title[:200], content=content),
            created_by=AssetOrigin.ai_chat,
            source=src_ref,
            changed_by=ChangedBy.ai,
            commit=False,
        )
        positions[str(card.id)] = BoardPosition(
            x=40.0 + (idx % 3) * 320.0,
            y=start_y + (idx // 3) * 230.0,
            w=240.0,
            h=160.0,
        ).model_dump()
        created.append(card)

    board["positions"] = positions
    book.board = board
    db.commit()
    follow_plan(db, user, book)
    return created
