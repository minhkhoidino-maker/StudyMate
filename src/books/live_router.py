"""Live co-editing WebSocket (v2 WP18). Protocol: see `src/books/live.py`."""

import asyncio
import contextlib

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from src.auth.deps import SESSION_COOKIE, current_user
from src.books import live, sharing
from src.core.errors import AppError
from src.db import SessionLocal
from src.models.tables import UserRow

router = APIRouter(tags=["live"])
CLOSE_NOT_FOUND = 4404  # not signed in, or not a member: looks like "no such Book"
WRITE_TYPES = {"lock", "heartbeat", "unlock", "crdt_update", "crdt_save"}


def _join(token: str | None, book_id: int) -> tuple[int, str]:
    """(user id, role) of a member of the Book, or AppError."""
    from src.books.service import get_book_for

    with SessionLocal() as db:
        user = current_user(sm_session=token, db=db)
        book = get_book_for(db, user, book_id)
        return user.id, sharing.role_of(db, user, book)


def _asset_in_book(db, book_id: int, asset_id: int) -> None:
    from src.models.tables import AssetRow

    asset = db.get(AssetRow, asset_id)
    if asset is None or asset.book_id != book_id or asset.deleted_at is not None:
        raise AppError("NOT_FOUND", "Asset not found", 404)


def handle(book_id: int, user_id: int, role: str, msg: dict) -> dict | None:
    """One client message; returns a reply for the sender only (others get room events)."""
    kind = msg.get("type")
    asset_id = msg.get("asset_id")
    if kind in WRITE_TYPES and role == "viewer":
        return {"type": "error", "code": "NOT_FOUND", "message": "Viewers cannot edit"}
    if not isinstance(asset_id, int):
        return {"type": "error", "code": "VALIDATION_ERROR", "message": "asset_id is required"}
    with SessionLocal() as db:
        try:
            _asset_in_book(db, book_id, asset_id)
            if kind in ("lock", "heartbeat"):
                if not live.lock(book_id, asset_id, user_id):
                    by = live.holder(book_id, asset_id)
                    return {"type": "lock_refused", "asset_id": asset_id, "by": by}
                if kind == "lock":
                    live.publish(book_id, {"type": "locked", "asset_id": asset_id, "by": user_id})
                return None
            if kind == "unlock":
                if live.unlock(book_id, asset_id, user_id):
                    _save(db, book_id, asset_id, user_id)
                    live.publish(book_id, {"type": "unlocked", "asset_id": asset_id,
                                           "by": user_id})  # fmt: skip
                return None
            if kind == "crdt_sync":
                update = live.state(db, book_id, asset_id)
                return {"type": "crdt_state", "asset_id": asset_id, "update": update}
            if kind == "crdt_update":
                waiting = live.apply(db, book_id, asset_id, str(msg.get("update", "")))
                live.publish(book_id, {"type": "crdt_update", "asset_id": asset_id,
                                       "update": msg["update"], "by": user_id})  # fmt: skip
                if waiting >= live.SAVE_EVERY:
                    _save(db, book_id, asset_id, user_id)
                return None
            if kind == "crdt_save":
                _save(db, book_id, asset_id, user_id)
                return None
        except AppError as exc:
            return {"type": "error", "code": exc.code, "message": exc.message}
    return {"type": "error", "code": "VALIDATION_ERROR", "message": f"unknown type {kind}"}


def _save(db, book_id: int, asset_id: int, user_id: int) -> None:
    version = live.save(db, db.get(UserRow, user_id), book_id, asset_id)
    if version is not None:
        live.publish(book_id, {"type": "saved", "asset_id": asset_id, "version": version,
                               "by": user_id})  # fmt: skip


def _leave(book_id: int, user_id: int) -> None:
    """A member left: their locks end and their merged text is saved."""
    with SessionLocal() as db:
        for asset_id in live.locks_of(book_id, user_id):
            live.unlock(book_id, asset_id, user_id)
            with contextlib.suppress(AppError):
                _save(db, book_id, asset_id, user_id)
            live.publish(book_id, {"type": "unlocked", "asset_id": asset_id, "by": user_id})


@router.websocket("/books/{book_id}/live")
async def live_socket(websocket: WebSocket, book_id: int) -> None:
    """Live co-editing of a shared Book: soft locks, pushed changes, merged Text boxes (WP18)."""
    try:
        user_id, role = await run_in_threadpool(
            _join, websocket.cookies.get(SESSION_COOKIE), book_id
        )
    except AppError:
        await websocket.close(code=CLOSE_NOT_FOUND)
        return
    await websocket.accept()
    seq = live.last_seq(book_id)
    await websocket.send_json({"type": "hello", "user_id": user_id, "role": role,
                               "locks": live.locks(book_id)})  # fmt: skip
    try:
        while True:
            for n, event in live.events_after(book_id, seq):
                seq = n
                await websocket.send_json(event)
            try:
                msg = await asyncio.wait_for(websocket.receive_json(), live.POLL_SECONDS)
            except TimeoutError:
                continue
            reply = await run_in_threadpool(handle, book_id, user_id, role, msg)
            if reply is not None:
                await websocket.send_json(reply)
    except (WebSocketDisconnect, RuntimeError):
        await run_in_threadpool(_leave, book_id, user_id)
