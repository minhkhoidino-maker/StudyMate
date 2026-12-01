"""Chat API routes. Owner: lead. Contract: docs/api.md."""

from fastapi import APIRouter, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from src.auth.deps import current_user
from src.chat import service, stream
from src.core import ratelimit
from src.core.config import get_settings
from src.core.errors import AppError
from src.db import get_db
from src.models.schemas import (
    ChatSend,
    ChatStreamEvent,
    Conversation,
    ConversationUpdate,
    Feedback,
    LessonView,
    Message,
    QuizResult,
    QuizSubmit,
    Response,
)
from src.models.tables import (
    ConversationRow,
    FeedbackRow,
    MessageRow,
    RequestLogRow,
    UserRow,
)
from src.orchestrator import teaching

router = APIRouter(tags=["chat"])


@router.get("/chat/suggestions", response_model=list[str])
def chat_suggestions(
    user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[str]:
    """Four suggested prompts from rules on deadlines and files (CHT-13)."""
    return service.suggested_prompts(db, user)


@router.post("/chat", response_model=Response)
def chat(
    body: ChatSend, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> Response:
    """Send a message to the assistant (CHT-01..05); rate-limited per user (R7)."""
    ratelimit.check(f"chat:{user.id}", get_settings().CHAT_PER_MINUTE, 60)
    return service.send_message(db, user, body)


@router.post(
    "/chat/stream",
    response_class=StreamingResponse,
    responses={200: {"model": ChatStreamEvent, "description": "text/event-stream of events"}},
)
def chat_stream(
    body: ChatSend, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> StreamingResponse:
    """The same as POST /chat, sent as Server-Sent Events while the answer is written (CHT-01,
    ADR 0014). Rate limit and a missing conversation fail before the stream starts."""
    ratelimit.check(f"chat:{user.id}", get_settings().CHAT_PER_MINUTE, 60)
    if body.conversation_id is not None:
        service.get_owned_conversation(db, user, body.conversation_id)
    return StreamingResponse(
        stream.stream_message(user.id, body),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@router.get("/conversations", response_model=list[Conversation])
def list_conversations(
    q: str | None = None, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[ConversationRow]:
    """List conversations, pinned first then newest; side chats are not listed (CHT-08, CHT-19)."""
    query = select(ConversationRow).where(
        ConversationRow.user_id == user.id,
        ConversationRow.parent_id.is_(None),  # no side chats
    )
    if q:
        query = query.where(ConversationRow.title.ilike(f"%{q}%"))
    query = query.order_by(ConversationRow.pinned.desc(), ConversationRow.id.desc()).limit(500)
    return list(db.scalars(query))


@router.get("/conversations/{conversation_id}/messages", response_model=list[Message])
def list_messages(
    conversation_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[MessageRow]:
    """Messages of one conversation, oldest first (CHT-08)."""
    service.get_owned_conversation(db, user, conversation_id)
    query = select(MessageRow).where(MessageRow.conversation_id == conversation_id)
    return list(db.scalars(query.order_by(MessageRow.id)))


@router.get("/chat/conversations/{conversation_id}/side", response_model=list[Conversation])
def list_side_chats(
    conversation_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> list[ConversationRow]:
    """The side chats of one main conversation, newest first (CHT-19)."""
    service.get_owned_conversation(db, user, conversation_id)
    query = select(ConversationRow).where(
        ConversationRow.user_id == user.id, ConversationRow.parent_id == conversation_id
    )
    return list(db.scalars(query.order_by(ConversationRow.id.desc())))


@router.patch("/conversations/{conversation_id}", response_model=Conversation)
def update_conversation(
    conversation_id: int,
    body: ConversationUpdate,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> ConversationRow:
    """Rename or pin a conversation (CHT-08)."""
    conv = service.get_owned_conversation(db, user, conversation_id)
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(conv, field, value)
    db.commit()
    return conv


@router.delete("/conversations/{conversation_id}", status_code=204)
def delete_conversation(
    conversation_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> None:
    """Delete a conversation, its messages and its evaluation logs (CHT-08)."""
    conv = service.get_owned_conversation(db, user, conversation_id)
    # CHT-19: side chats go with their main chat. Deleted explicitly: a database made before
    # v1.22 has the parent_id column without the cascading foreign key.
    side_ids = list(
        db.scalars(select(ConversationRow.id).where(ConversationRow.parent_id == conv.id))
    )
    db.execute(delete(RequestLogRow).where(RequestLogRow.conversation_id.in_([conv.id, *side_ids])))
    db.execute(delete(ConversationRow).where(ConversationRow.id.in_(side_ids)))
    db.delete(conv)
    db.commit()


@router.post("/messages/{message_id}/feedback", status_code=204)
def give_feedback(
    message_id: int,
    body: Feedback,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> None:
    """Thumbs up/down on an assistant answer; replaces earlier feedback (CHT-09)."""
    if body.message_id != message_id:  # BUG-18: a bad body is a validation error, not a 404
        details = [{"field": "message_id", "msg": "must be the message in the path"}]
        raise AppError("VALIDATION_ERROR", "Invalid input", 422, details)
    message = db.get(MessageRow, message_id)
    if message is None:
        raise AppError("NOT_FOUND", "Message not found", 404)
    service.get_owned_conversation(db, user, message.conversation_id)
    row = db.scalar(select(FeedbackRow).where(FeedbackRow.message_id == message_id))
    if row is None:
        row = FeedbackRow(message_id=message_id, rating=body.rating)
        db.add(row)
    row.rating = body.rating
    row.reason = body.reason.value if body.reason else None
    db.commit()


@router.get("/chat/conversations/{conversation_id}/lesson", response_model=LessonView)
def get_conversation_lesson(
    conversation_id: int, user: UserRow = Depends(current_user), db: Session = Depends(get_db)
) -> LessonView:
    """Return the active/latest lesson tree of a conversation, or 404 (CHT-17)."""
    service.get_owned_conversation(db, user, conversation_id)
    return teaching.lesson_view(db, user, conversation_id)


@router.post("/chat/lessons/{lesson_id}/quiz", response_model=QuizResult)
def submit_lesson_quiz(
    lesson_id: int,
    body: QuizSubmit,
    user: UserRow = Depends(current_user),
    db: Session = Depends(get_db),
) -> QuizResult:
    """Grade a unit quiz deterministically by code and record LessonAnswer rows (CHT-17)."""
    return teaching.grade_unit_quiz(db, user, lesson_id, body)
