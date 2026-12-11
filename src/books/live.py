"""Live co-editing of a shared Book (v2 WP18, Book note "Live co-editing", D13).

Step 1 — **soft lock per asset** and **push**: one member edits an asset at a time (a lock lasts
LOCK_SECONDS and is renewed by heartbeats); every saved change of the Book is pushed to the other
members at once. Step 2 — **live merge for Text boxes**: Yjs-compatible updates (pycrdt) from
several members are merged into one text and saved as a normal asset version (measured; stars
only for the creator).

One WebSocket per Book: `/api/v1/books/{id}/live`, signed in by the session cookie; viewers
receive, the owner and editors also send. State lives in memory in this process (no background
workers, ADR 0005): with several server processes each keeps its own rooms.

Messages are JSON objects with a `type`:
- client → server: `lock`, `heartbeat`, `unlock` (`asset_id`); `crdt_sync` (`asset_id`) →
  `crdt_state`; `crdt_update` (`asset_id`, `update` = base64 Yjs update); `crdt_save`.
- server → client: `hello`, `locked`, `lock_refused`, `unlocked`, `asset_changed`,
  `asset_added`, `asset_trashed`, `crdt_state`, `crdt_update`, `saved`, `error`.
"""

import base64
import threading
import time
from dataclasses import dataclass, field

from pycrdt import Doc, Text
from sqlalchemy.orm import Session

from src.core.errors import AppError

LOCK_SECONDS = 30.0  # a lock without a heartbeat ends after this
SAVE_EVERY = 20  # CRDT updates between two automatic saves
EVENTS_KEPT = 500  # per Book
POLL_SECONDS = 0.25  # how often a connection looks for new events
TEXT_KEY = "markdown"


@dataclass
class _Lock:  # not app data: in-memory lock of one asset
    user_id: int
    until: float


@dataclass
class _Live:  # not app data: in-memory merge state of one Text box
    doc: Doc
    version: int
    dirty: int = 0


@dataclass
class _Room:  # not app data: the live state of one Book
    events: list[tuple[int, dict]] = field(default_factory=list)
    seq: int = 0
    locks: dict[int, _Lock] = field(default_factory=dict)
    texts: dict[int, _Live] = field(default_factory=dict)


_rooms: dict[int, _Room] = {}
_guard = threading.RLock()


def _room(book_id: int) -> _Room:
    with _guard:
        return _rooms.setdefault(book_id, _Room())


def reset() -> None:
    """Forget every room (tests)."""
    with _guard:
        _rooms.clear()


def publish(book_id: int, event: dict) -> None:
    """Push an event to every member connected to the Book (thread-safe; called by the REST
    routes after their commit too)."""
    room = _room(book_id)
    with _guard:
        room.seq += 1
        room.events.append((room.seq, event))
        del room.events[:-EVENTS_KEPT]


def events_after(book_id: int, seq: int) -> list[tuple[int, dict]]:
    with _guard:
        return [(n, e) for n, e in _room(book_id).events if n > seq]


def last_seq(book_id: int) -> int:
    with _guard:
        return _room(book_id).seq


# --- Step 1: soft locks ------------------------------------------------------------------------


def holder(book_id: int, asset_id: int, now: float | None = None) -> int | None:
    """Who holds the lock of an asset now, or None."""
    now = time.monotonic() if now is None else now
    with _guard:
        lock = _room(book_id).locks.get(asset_id)
        return lock.user_id if lock is not None and lock.until > now else None


def lock(book_id: int, asset_id: int, user_id: int, now: float | None = None) -> bool:
    """Take or renew the lock; False when another member holds it."""
    now = time.monotonic() if now is None else now
    with _guard:
        current = holder(book_id, asset_id, now)
        if current not in (None, user_id):
            return False
        _room(book_id).locks[asset_id] = _Lock(user_id, now + LOCK_SECONDS)
        return True


def unlock(book_id: int, asset_id: int, user_id: int) -> bool:
    with _guard:
        room = _room(book_id)
        lock = room.locks.get(asset_id)
        if lock is None or lock.user_id != user_id:
            return False
        del room.locks[asset_id]
        return True


def locks(book_id: int) -> dict[int, int]:
    """asset_id → user_id of the locks held now."""
    now = time.monotonic()
    with _guard:
        return {a: lock.user_id for a, lock in _room(book_id).locks.items() if lock.until > now}


def locks_of(book_id: int, user_id: int) -> list[int]:
    return [a for a, u in locks(book_id).items() if u == user_id]


def check_edit(book_id: int, asset_id: int, user_id: int) -> None:
    """A REST edit of an asset another member is editing → 409 ASSET_LOCKED."""
    current = holder(book_id, asset_id)
    if current is not None and current != user_id:
        raise AppError("ASSET_LOCKED", "A classmate is editing this asset right now", 409,
                       {"by": current})  # fmt: skip


# --- Step 2: CRDT merge of Text boxes ----------------------------------------------------------


def _b64(data: bytes) -> str:
    return base64.b64encode(data).decode()


def _live_text(db: Session, book_id: int, asset_id: int) -> _Live:
    """The merge state of a Text box, (re)built from the saved text when it changed elsewhere."""
    from src.models.tables import AssetRow

    asset = db.get(AssetRow, asset_id)
    if asset is None or asset.book_id != book_id or asset.deleted_at is not None:
        raise AppError("NOT_FOUND", "Asset not found", 404)
    if asset.format != "text":
        raise AppError("VALIDATION_ERROR", "Live merge is for Text boxes only", 422)
    room = _room(book_id)
    with _guard:
        live = room.texts.get(asset_id)
        if live is None or (live.version != asset.version and not live.dirty):
            doc = Doc()
            text = doc.get(TEXT_KEY, type=Text)
            text += (asset.content or {}).get("markdown", "")
            live = _Live(doc=doc, version=asset.version)
            room.texts[asset_id] = live
        return live


def state(db: Session, book_id: int, asset_id: int) -> str:
    """The whole document as one base64 update, for a client that joins."""
    live = _live_text(db, book_id, asset_id)
    with _guard:
        return _b64(live.doc.get_update())


def apply(db: Session, book_id: int, asset_id: int, update: str) -> int:
    """Merge one client update; returns how many updates wait to be saved."""
    live = _live_text(db, book_id, asset_id)
    try:
        data = base64.b64decode(update, validate=True)
    except ValueError as exc:
        raise AppError("VALIDATION_ERROR", "update must be base64", 422) from exc
    with _guard:
        try:
            live.doc.apply_update(data)
        except Exception as exc:  # pycrdt raises a plain error on a broken update
            raise AppError("VALIDATION_ERROR", "Not a Yjs update", 422) from exc
        live.dirty += 1
        return live.dirty


def merged_text(book_id: int, asset_id: int) -> str | None:
    with _guard:
        live = _room(book_id).texts.get(asset_id)
        return None if live is None else str(live.doc.get(TEXT_KEY, type=Text))


def save(db: Session, user, book_id: int, asset_id: int) -> int | None:
    """Save the merged text as a new asset version (A01 measure, stars to the creator only).
    Returns the new version, or None when nothing changed. Commits."""
    from src.books.assets import update_asset
    from src.models.schemas import AssetUpdate, TextContent

    with _guard:
        live = _room(book_id).texts.get(asset_id)
        if live is None or not live.dirty:
            return None
        text = str(live.doc.get(TEXT_KEY, type=Text))
    row = update_asset(
        db, user, asset_id, AssetUpdate(content=TextContent(markdown=text)), live_save=True
    )
    with _guard:
        live.version, live.dirty = row.version, 0
    return row.version
