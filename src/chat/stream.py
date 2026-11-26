"""POST /chat/stream: the chat answer as Server-Sent Events while it is written (CHT-01, ADR 0014).

The pipeline stays synchronous. It runs in a worker thread with its own database session and
puts events into a queue; the response reads the queue and sends each event as one SSE line:

    status(understanding) → status(searching_files) → status(writing) → delta … → [replace] → done

`done` carries the same Response as POST /chat (stored the same way). `replace` comes first when
the final answer differs from the streamed text, because the checks rewrote it or the AI failed
half-way and the fallback text answered instead.
"""

import logging
import queue
import threading
from collections.abc import Iterator

from src.chat import service
from src.core.errors import AppError
from src.db import SessionLocal
from src.models.schemas import ChatSend, ChatStreamEvent, ChatStreamKind, ChatStreamStep
from src.models.tables import UserRow

log = logging.getLogger("studymate.chat")
_END = object()


def _sse(event: ChatStreamEvent) -> str:
    return f"data: {event.model_dump_json(exclude_none=True)}\n\n"


def _run(user_id: int, body: ChatSend, events: queue.Queue) -> None:
    """Worker thread: send the message and report every step into `events`."""

    def progress(step: ChatStreamStep) -> None:
        events.put(ChatStreamEvent(kind=ChatStreamKind.status, step=step))

    def on_text(piece: str) -> None:
        if piece:
            events.put(ChatStreamEvent(kind=ChatStreamKind.delta, text=piece))
        else:  # the AI started writing
            progress(ChatStreamStep.writing)

    try:
        with SessionLocal() as db:
            user = db.get(UserRow, user_id)
            if user is None:
                raise AppError("UNAUTHORIZED", "Please sign in", 401)
            response = service.send_message(db, user, body, progress=progress, on_text=on_text)
        events.put(ChatStreamEvent(kind=ChatStreamKind.done, response=response))
    except AppError as exc:
        events.put(ChatStreamEvent(kind=ChatStreamKind.error, code=exc.code, text=exc.message))
    except Exception:
        log.exception("Chat stream failed")
        events.put(
            ChatStreamEvent(
                kind=ChatStreamKind.error, code="INTERNAL_ERROR", text="Something went wrong"
            )
        )
    finally:
        events.put(_END)


def stream_message(user_id: int, body: ChatSend) -> Iterator[str]:
    """SSE lines for one chat message (CHT-01). If the browser leaves early, the worker still
    finishes and stores the answer, exactly like POST /chat."""
    events: queue.Queue = queue.Queue()
    threading.Thread(target=_run, args=(user_id, body, events), daemon=True).start()
    streamed: list[str] = []
    while (event := events.get()) is not _END:
        if event.kind == ChatStreamKind.delta:
            streamed.append(event.text)
        elif event.kind == ChatStreamKind.done and streamed:
            final = event.response.text
            if final.strip() != "".join(streamed).strip():
                yield _sse(ChatStreamEvent(kind=ChatStreamKind.replace, text=final))
        yield _sse(event)
