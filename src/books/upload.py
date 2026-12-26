"""The "has a file" dialog (Q1): a file becomes a new Book, new assets in a Book, or grows one
asset; and a web course becomes a Book with one asset per chapter (A13, v2 WP05).

The file is read and cut before anything is saved, so a file that cannot be read leaves nothing
behind. The original is kept as a StoredFile of the Book (downloadable, cited by page); its
pictures become Image assets with their own files. Low-confidence cuts go to the AI referee
(seam S6), which sees the outline only.
"""

import re
import struct
from pathlib import Path

from pydantic import ValidationError
from sqlalchemy.orm import Session

from src.ai.llm import LLMClient, load_prompt
from src.books import assets as asset_service
from src.books import files
from src.books.convert import (
    PIECE_MAX,
    PIECE_MIN,
    apply_proposal,
    as_markdown,
    build_pieces,
    cut_quality,
    file_confidence,
    link_of,
    outline,
    piece_sizes,
    piece_text,
    prepare,
    split_blocks,
)
from src.books.organize import organize
from src.books.service import create_book, follow_plan, get_book_for
from src.books.structure import Picture, read_structure
from src.core.errors import AppError
from src.models.schemas import (
    IMAGE_FILE_TYPES,
    VIDEO_FILE_TYPES,
    AssetCreate,
    AssetOrigin,
    AssetPiece,
    AssetSourceRef,
    AssetUpdate,
    BookCreate,
    BookSource,
    ChangedBy,
    CourseBookCreate,
    FileContent,
    FileStatus,
    FileStructure,
    ImageContent,
    LinksContent,
    SafetyKind,
    SplitPiece,
    SplitProposal,
    TextContent,
    UploadMode,
    VideoContent,
)
from src.models.tables import AssetRow, BookRow, SafetyEventRow, StoredFileRow, UserRow
from src.referee import review
from src.safeguards.ai_scan import rules_attack
from src.safeguards.source_tag import source_tag

MAX_OUTLINE_CHARS = 24_000  # a longer outline is not sent to AI; the algorithm's cut stays
MAX_COURSE_PREFACE = 40  # words before the first chapter that do not need their own asset
MAX_PIECES = 500  # SplitProposal holds at most this many pieces
MAX_CONCISE_ASSETS = 4  # cap auto-split assets on upload to avoid flooding the whiteboard
MERGE_FIELDS = {"quiz": "items", "flashcard": "cards", "links": "links"}
_EXTENSION_OF = {"image/png": "png", "image/jpeg": "jpg", "image/webp": "webp"}
# Browsers send `"`, CR and LF in a file name as %22, %0D and %0A (HTML multipart form rules);
# only these come back, so a real "100%25.pdf" keeps its name (B06).
_BROWSER_ESCAPES = {"%22": '"', "%0D": " ", "%0A": " "}


def browser_name(name: str) -> str:
    """The file name the student sees, undoing the browser's escapes (A13, B06)."""
    for code, char in _BROWSER_ESCAPES.items():
        name = name.replace(code, char).replace(code.lower(), char)
    return name


# --- Reading the file ----------------------------------------------------------------------------


def mp4_seconds(data: bytes) -> int | None:
    """Duration from an MP4's movie header, or None (A13: title and duration from metadata)."""
    at = data.find(b"mvhd")
    if at < 0 or len(data) < at + 32:
        return None
    if data[at + 4] == 1:  # version 1: 64-bit times
        scale, duration = struct.unpack(">IQ", data[at + 24 : at + 36])
    else:
        scale, duration = struct.unpack(">II", data[at + 16 : at + 24])
    return round(duration / scale) if scale and duration < 2**32 - 1 else None


def choose_cut(
    db: Session, user: UserRow, structure: FileStructure, name: str
) -> tuple[list[AssetPiece], float]:
    """The assets of a file and how sure the cut is. When the algorithm is unsure, AI sees the
    outline and may move the cuts; the referee keeps its version only when the pieces stay in
    the size range and the cut measures better (A13 "AI check", A17)."""
    ready = prepare(structure)
    spans = split_blocks(ready.blocks)
    pieces = build_pieces(ready, spans, name)
    confidence = file_confidence(pieces)
    shown = outline(ready.blocks, spans)
    if len(spans) > MAX_PIECES:  # B04: a huge one-line file used to end in a 500
        raise AppError(
            "VALIDATION_ERROR",
            f"This file is too long: it would make {len(spans)} parts and the limit is "
            f"{MAX_PIECES}. Split it into smaller files",
            422,
        )
    own = SplitProposal(pieces=[SplitPiece(first_block=start) for start, _ in spans] or [_FIRST])

    def ask(client: LLMClient) -> SplitProposal:
        return client.generate_json(
            load_prompt("split_file"), source_tag(shown, file=name), SplitProposal
        )

    def starts(proposal: SplitProposal) -> tuple[list[int], list[int]]:
        return [piece.first_block for piece in proposal.pieces], sorted(proposal.as_text)

    def small(sizes: list[float]) -> int:
        return sum(size < PIECE_MIN for size in sizes)

    def valid(proposal: SplitProposal) -> bool:
        changed = apply_proposal(ready, proposal, name)
        if changed is None:
            return False
        sizes = piece_sizes(changed[0].blocks, changed[1])
        most = max(PIECE_MAX, *piece_sizes(ready.blocks, spans))
        return max(sizes) <= most and small(sizes) <= small(piece_sizes(ready.blocks, spans))

    def quality(proposal: SplitProposal) -> float:
        changed = apply_proposal(ready, proposal, name)
        return cut_quality(changed[0].blocks, changed[1]) if changed else 0.0

    decision = review(
        db,
        user,
        "A13",
        {"file": name, "outline": shown},
        own,
        confidence,
        ask if len(ready.blocks) > 1 and len(shown) <= MAX_OUTLINE_CHARS else None,
        hard_checks=valid,
        metric=quality,
        same=lambda a, b: starts(a) == starts(b),
    )
    if decision.used_ai:
        pieces = apply_proposal(ready, decision.result, name)[2]  # type: ignore[index]
    return pieces, confidence


_FIRST = SplitPiece(first_block=0)


def _read(
    db: Session, user: UserRow, path: Path, file_type: str, stem: str, data: bytes
) -> tuple[list[AssetPiece], list[Picture], int, float]:
    """(pieces, pictures, page count, confidence) of a stored file, or 422."""
    title = stem[:200] or "—"
    if file_type in IMAGE_FILE_TYPES:  # its text is read by OCR (A03, WP19)
        return [AssetPiece(title=title, content=ImageContent(), pages=[1], image=-1)], [], 1, 1
    if file_type in VIDEO_FILE_TYPES:
        seconds = mp4_seconds(data) if file_type == "mp4" else None
        content = VideoContent.model_construct(
            format="video", file_id=None, url=None, duration_s=seconds
        )
        piece = AssetPiece.model_construct(
            title=title, content=content, pages=[], headings=[], image=-1, confidence=1
        )
        return [piece], [], 1, 1
    try:
        structure, pictures = read_structure(path, file_type)
    except Exception as exc:  # noqa: BLE001 - any parser failure is the same to the student
        raise AppError(
            "VALIDATION_ERROR",
            "This file could not be read. It may be damaged or protected by a password",
            422,
        ) from exc
    pieces, confidence = choose_cut(db, user, structure, title)
    if not pieces:
        raise AppError("VALIDATION_ERROR", "No text or pictures were found in this file", 422)
    return pieces, pictures, structure.page_count, confidence


# --- Saving --------------------------------------------------------------------------------------


def _store_file(
    db: Session, user: UserRow, book: BookRow, name: str, file_type: str, path: Path, pages: int
) -> StoredFileRow:
    row = StoredFileRow(
        user_id=user.id,
        course_id=book.course_id if book.user_id == user.id else None,
        book_id=book.id,
        name=name[:255],
        file_type=file_type,
        size_bytes=path.stat().st_size,
        storage_path=str(path),
        status=FileStatus.ready.value,
        page_count=pages,
    )
    db.add(row)
    db.flush()
    return row


def _flag_instructions(
    db: Session, user: UserRow, row: StoredFileRow, pieces: list[AssetPiece]
) -> None:
    """Text that gives orders to the AI is marked and logged; the assets stay usable (LIB-03)."""
    found = next((hit for piece in pieces if (hit := rules_attack(piece_text(piece)))), None)
    if found:
        row.flagged = True
        detail = f"file {row.id} {row.name}: {found}"[:500]
        kind = SafetyKind.injection_in_file.value
        db.add(SafetyEventRow(user_id=user.id, kind=kind, detail=detail))


class _Saver:
    """Saves the pieces of one file into one Book, in file order."""

    def __init__(
        self, db: Session, user: UserRow, book: BookRow, original: StoredFileRow, stem: str
    ) -> None:
        self.db, self.user, self.book, self.original, self.stem = db, user, book, original, stem
        self.picture_files: dict[int, StoredFileRow] = {-1: original}

    def add_pictures(self, pictures: list[Picture], paths: list[Path]) -> None:
        for number, ((page, _, mime), path) in enumerate(zip(pictures, paths, strict=True)):
            kind = _EXTENSION_OF[mime]
            name = f"{self.stem[:200]} – p{page}-{number + 1}.{kind}"
            row = _store_file(self.db, self.user, self.book, name, kind, path, 1)
            self.picture_files[number] = row

    def source(self, piece: AssetPiece, order: int) -> AssetSourceRef:
        return AssetSourceRef(
            file_id=self.original.id,
            pages=piece.pages,
            order=order,
            headings=[heading[:300] for heading in piece.headings],
            confidence=piece.confidence,
        )

    def save(self, piece: AssetPiece, order: int) -> AssetRow:
        content = piece.content
        if piece.image is not None:
            file_id = self.picture_files[piece.image].id
            content = content.model_copy(update={"file_id": file_id})
        return asset_service.create_asset(
            self.db,
            self.user,
            self.book.id,
            AssetCreate(title=piece.title, content=content.model_dump()),
            AssetOrigin.file,
            self.source(piece, order),
            ChangedBy.algorithm,
            commit=False,
        )


def _merged_content(target: AssetRow, pieces: list[AssetPiece], stem: str) -> tuple[dict, list]:
    """(new content of the asset, pieces that do not fit its format). Nothing already in the
    asset changes: a Text box gets a new section, a quiz, cards or links get more items."""
    content = dict(target.content or {})
    if target.format == "text":
        added = [piece for piece in pieces if piece.image is None]
        sections = [f"## {stem}"]
        for piece in added:
            heading = [] if len(added) == 1 and piece.title == stem else [f"### {piece.title}"]
            sections.append("\n\n".join([*heading, as_markdown(piece)]))
        if added:
            before = str(content.get("markdown", "")).rstrip()
            content["markdown"] = "\n\n".join([before, *sections]).strip()
        return content, [piece for piece in pieces if piece.image is not None]
    field = MERGE_FIELDS[target.format]
    fitting = [piece for piece in pieces if piece.content.format == target.format]
    if not fitting:
        raise AppError("VALIDATION_ERROR", f"This file has no {target.format} to add", 422)
    items = [item for piece in fitting for item in getattr(piece.content, field)]
    content[field] = [*content.get(field, []), *(item.model_dump() for item in items)]
    return content, [piece for piece in pieces if piece.content.format != target.format]


def _compact_pieces(pieces: list[AssetPiece], limit: int = MAX_CONCISE_ASSETS) -> list[AssetPiece]:
    """Group excess text pieces so large documents don't spam dozens of whiteboard cards. Only
    text counts: pictures and card sets of a slide deck never squeeze all its text into one."""
    text_pieces = [p for p in pieces if p.image is None and p.content.format == "text"]
    other_pieces = [p for p in pieces if not (p.image is None and p.content.format == "text")]
    text_budget = max(1, limit)
    if len(text_pieces) <= text_budget:
        return pieces
    group_size = (len(text_pieces) + text_budget - 1) // text_budget
    grouped: list[AssetPiece] = []
    for i in range(0, len(text_pieces), group_size):
        chunk = text_pieces[i : i + group_size]
        if len(chunk) == 1:
            grouped.append(chunk[0])
            continue
        body = "\n\n".join(
            f"### {p.title}\n\n{as_markdown(p)}" if idx > 0 else as_markdown(p)
            for idx, p in enumerate(chunk)
        )
        pages = sorted({pg for p in chunk for pg in p.pages})
        headings = [h for p in chunk for h in p.headings][:10]
        # the card is named after every section it holds, not only the first one
        title = " · ".join(dict.fromkeys(p.title for p in chunk))
        grouped.append(
            AssetPiece.model_construct(
                title=title if len(title) <= 200 else title[:199] + "…",
                content=TextContent(markdown=body[:190_000]),
                pages=pages,
                headings=headings,
                image=None,
                confidence=min(p.confidence for p in chunk),
            )
        )
    return [*grouped, *other_pieces]


def attach_file(
    db: Session,
    user: UserRow,
    book_id: int,
    name: str,
    data: bytes,
    title: str | None = None,
    description: str = "",
) -> AssetRow:
    """Attach a study document directly as one downloadable File card (no A13 splitting)."""
    book = get_book_for(db, user, book_id, "edit")
    clean_name = Path(browser_name(name)).name or "document"
    ext = files.doc_card_file_type(clean_name)
    checked = files.checked_bytes(ext, data)
    files.check_quota(db, user, len(checked))
    path = files.write_bytes(user.id, ext, checked)
    card_title = ((title or "").strip() or " ".join(Path(clean_name).stem.split()) or clean_name)[
        :200
    ]
    try:
        stored = _store_file(db, user, book, clean_name, ext, path, 1)
        content = FileContent(
            file_id=stored.id,
            filename=clean_name[:255],
            file_type=ext,
            size_bytes=len(checked),
            description=(description or "").strip()[:5000],
        )
        asset = asset_service.create_asset(
            db,
            user,
            book.id,
            AssetCreate(title=card_title, content=content.model_dump()),
            AssetOrigin.file,
            AssetSourceRef(file_id=stored.id, pages=[1], order=0, headings=[], confidence=1.0),
            ChangedBy.user,
            commit=False,
        )
        db.commit()
        db.refresh(asset)
        return asset
    except Exception:
        db.rollback()
        files.unlink_all([path])
        raise


def upload(
    db: Session,
    user: UserRow,
    name: str,
    data: bytes,
    mode: UploadMode = UploadMode.new_book,
    book_id: int | None = None,
    asset_id: int | None = None,
    course_id: int | None = None,
    ai_build: bool | None = None,
) -> dict:
    """Turn an uploaded file into a Book, into assets of a Book, or into more of one asset (A13).
    When `ai_build` is passed for a new document Book, algorithmic splitting is skipped: `False` or
    unavailable/failing AI leaves an empty whiteboard with the file kept; `True` + AI runs 2-step
    AI chapter building."""
    name = Path(browser_name(name)).name
    file_type = files.book_file_type(name)
    data = files.checked_bytes(file_type, data)
    stem = " ".join(Path(name).stem.split())[:120] or "—"
    book = target = None
    if mode == UploadMode.into_book:
        if book_id is None:
            raise AppError("VALIDATION_ERROR", "Choose the Book to add this file to", 422)
        book = get_book_for(db, user, book_id, "edit")
    elif mode == UploadMode.merge_asset:
        if asset_id is None:
            raise AppError("VALIDATION_ERROR", "Choose the asset to add this file to", 422)
        target = asset_service.get_asset_for(db, user, asset_id, "edit")
        if target.format != "text" and target.format not in MERGE_FIELDS:
            message = "Only a Text box, a quiz, flash cards or links can take in a file"
            raise AppError("VALIDATION_ERROR", message, 422)
        book = db.get(BookRow, target.book_id)
    files.check_quota(db, user, len(data))

    paths = [files.write_bytes(user.id, file_type, data)]

    # AI-first document upload path (v2.23): never auto-build cards with the algorithm
    if (
        ai_build is not None
        and mode == UploadMode.new_book
        and file_type not in IMAGE_FILE_TYPES
        and file_type not in VIDEO_FILE_TYPES
    ):
        from src.ai.llm import LLMError
        from src.ai.mode import ai_available
        from src.books import ai_build as ai_builder

        try:
            try:
                structure, _ = read_structure(paths[0], file_type)
            except Exception as exc:  # noqa: BLE001
                raise AppError(
                    "VALIDATION_ERROR",
                    "This file could not be read. It may be damaged or protected by a password",
                    422,
                ) from exc
            if not structure.blocks:
                raise AppError(
                    "VALIDATION_ERROR", "No text or pictures were found in this file", 422
                )
            body = BookCreate(name=stem, course_id=course_id)
            book = create_book(db, user, body, BookSource.file, commit=False)
            original = _store_file(db, user, book, name, file_type, paths[0], structure.page_count)
            # Flag prompt-injection attempts on the raw document text (LIB-03)
            raw_joined = "\n".join((b.text or "") for b in structure.blocks)
            if found_attack := rules_attack(raw_joined):
                original.flagged = True
                db.add(
                    SafetyEventRow(
                        user_id=user.id,
                        kind=SafetyKind.injection_in_file.value,
                        detail=f"file {original.id} {original.name}: {found_attack}"[:500],
                    )
                )
            made: list[AssetRow] = []
            ai_jobs: list[tuple[int, str, bool]] = []
            confidence = 1.0
            if ai_build and ai_available(user):
                try:
                    made, ai_jobs = ai_builder.create_chapter_skeletons(
                        db, user, book, original, structure
                    )
                except LLMError:
                    made, ai_jobs, confidence = [], [], 0.0
            db.commit()
        except Exception:
            db.rollback()
            files.unlink_all(paths)
            raise
        follow_plan(db, user, book)
        return {
            "book": book,
            "file": original,
            "assets": made,
            "confidence": confidence,
            "_ai_jobs": ai_jobs,
        }
    try:
        pieces, pictures, pages, confidence = _read(db, user, paths[0], file_type, stem, data)
        files.check_quota(db, user, len(data) + sum(len(blob) for _, blob, _ in pictures))
        for _, blob, mime in pictures:
            paths.append(files.write_bytes(user.id, _EXTENSION_OF[mime], blob))
        if book is None:
            source = BookSource.image if file_type in IMAGE_FILE_TYPES else BookSource.file
            body = BookCreate(name=stem, course_id=course_id)
            book = create_book(db, user, body, source, commit=False)
        original = _store_file(db, user, book, name, file_type, paths[0], pages)
        _flag_instructions(db, user, original, pieces)
        saver = _Saver(db, user, book, original, stem)
        saver.add_pictures(pictures, paths[1:])
        if target is None:
            pieces = _compact_pieces(pieces)
        made: list[AssetRow] = []
        if target is not None:
            content, rest = _merged_content(target, pieces, stem)
            try:
                change = AssetUpdate(content=content)
            except ValidationError:
                message = "The asset would become too long. Add the file as a new asset instead"
                raise AppError("VALIDATION_ERROR", message, 422) from None
            if target.source is None:
                target.source = AssetSourceRef(file_id=original.id).model_dump(mode="json")
            made = [saver.save(piece, order) for order, piece in enumerate(rest)]
            asset_service.update_asset(db, user, target.id, change, ChangedBy.algorithm)
            made.insert(0, target)
        else:
            made = [saver.save(piece, order) for order, piece in enumerate(pieces)]
        db.commit()
    except Exception:
        db.rollback()
        files.unlink_all(paths)
        raise
    if len(made) > 1:
        organize(db, user, book.id)  # A02 right after File → Book
    follow_plan(db, user, book)
    return {"book": book, "file": original, "assets": made, "confidence": round(confidence, 3)}


# --- Web course → Book ---------------------------------------------------------------------------

_SOURCES_HEADING = re.compile(r"^(nguồn|sources|references|tài liệu tham khảo)\W*$", re.IGNORECASE)


def course_pieces(markdown: str, title: str) -> list[AssetPiece]:
    """One Text box per `##` section of a web course, and its source list as a Links asset
    (A13 step 5). Text before the first chapter is its own introduction, unless it is only a
    line or two: then it opens the first chapter."""
    sections: list[tuple[str, list[str]]] = [(title, [])]
    fenced = False
    for line in markdown.splitlines():
        fenced ^= line.lstrip().startswith("```")
        heading = re.match(r"^##\s+(.+?)\s*#*$", line) if not fenced else None
        if heading:
            sections.append((heading.group(1), []))
        elif not (re.match(r"^#\s+\S", line) and not sections[0][1]):  # the course's own title
            sections[-1][1].append(line)
    preface = "\n".join(sections[0][1]).strip()
    if len(sections) > 1 and preface and len(preface.split()) <= MAX_COURSE_PREFACE:
        sections = [(sections[1][0], [preface, "", *sections[1][1]]), *sections[2:]]
    pieces = []
    for name, lines in sections:
        text = "\n".join(lines).strip()
        if not text:
            continue
        links = [link_of(line) for line in lines if line.strip()]
        content = TextContent(markdown=text)
        if _SOURCES_HEADING.match(name) and links and all(links):
            content = LinksContent(links=links)
        pieces.append(AssetPiece(title=re.sub(r"[*_`]", "", name)[:200], content=content))
    return pieces


def book_from_course(db: Session, user: UserRow, body: CourseBookCreate) -> dict:
    """Save the web course the student accepted as a new Book (Q1 "No file", CHT-16). Nothing is
    stored before the button is pressed (AGENTS.md 6.9)."""
    pieces = course_pieces(body.markdown, body.title)
    if not pieces:
        raise AppError("VALIDATION_ERROR", "The course is empty", 422)
    try:
        create = BookCreate(name=body.title, course_id=body.course_id)
        book = create_book(db, user, create, BookSource.web_course, commit=False)
        made = [
            asset_service.create_asset(
                db,
                user,
                book.id,
                AssetCreate(title=piece.title, content=piece.content.model_dump()),
                AssetOrigin.ai_chat,
                AssetSourceRef(order=order),
                ChangedBy.ai,
                commit=False,
            )
            for order, piece in enumerate(pieces)
        ]
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"book": book, "file": None, "assets": made, "confidence": 1}
