"""The butler: the global chat box that acts on command (A20, v2 WP16).

A message is read with rules first and AI when unsure. A command becomes a plan of catalogue
actions (seam S11), each dry-run with the page's own checks; the butler describes the plan and the
student answers in their own words ("ok", "no", "ok but not Sunday": rules for clear yes / no, AI
for the rest). A confirmed plan runs one action per call, so the page updates live; Stop halts it
and Undo reverses what was done, in reverse order, while the chat exists. Questions go to the
chat answer (Books first, with citations). Without AI the butler is off (D10): every page still
works by hand.
"""

import re
import uuid
from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from src.ai.llm import LLMError, get_llm, load_prompt
from src.ai.mode import ai_available
from src.books.sharing import allowed, visible_book_ids
from src.butler import catalogue
from src.core.errors import AppError
from src.db import utcnow
from src.models.schemas import (
    BookCreate,
    ButlerAction,
    ButlerActionStatus,
    ButlerConfirm,
    ButlerMessage,
    ButlerPlanRefresh,
    ButlerReply,
    ButlerRestDay,
    ButlerSessionMove,
    ButlerSessionRef,
    ButlerTaskEdit,
    ButlerTaskRef,
    ChatActionOp,
    ChatSend,
    LectureCreate,
)
from src.models.tables import BookRow, ButlerActionRow, ConversationRow, UserRow
from src.planner import chat_actions, quick_add
from src.retrieval.search import _fold
from src.safeguards.policy import detect_language

MAX_ACTIONS = 20  # bigger jobs are split
_YES = re.compile(
    r"^\s*(ok(ay)?|yes|yep|yeah|sure|go( ahead)?|do it|đ[ồo]ng ý|được|ok luôn|ừ|uh|có|chốt|làm đi)"
    r"\s*[.!]*\s*(nhé|nha|đi|ạ)?\s*[.!]*\s*$",
    re.IGNORECASE,
)
_NO = re.compile(
    r"^\s*(no|nope|cancel|stop|không|thôi|hủy|huỷ|đừng|khỏi)\b(?!.*\b(but|nhưng)\b)",
    re.IGNORECASE,
)
_PIECES = re.compile(r"\s*(?:;|\n|,?\s+(?:and then|then|rồi|sau đó)\s+)", re.IGNORECASE)
_REST = re.compile(r"\b(rest day|day off|nghỉ học|ngày nghỉ|cho (mình|tôi|em) nghỉ|nghỉ)\b", re.I)
_BOOK = re.compile(
    r"\b(?:create|make|new|tạo)\s+(?:a\s+|một\s+|cuốn\s+)?(?:book|sách)\s+"
    r"(?:called\s+|named\s+|tên\s+(?:là\s+)?)?[\"“']?(?P<name>[^\"”']{2,120})[\"”']?\s*$",
    re.IGNORECASE,
)
_LECTURE = re.compile(
    r"\b(create|make|start|build|tạo|làm)\b.{0,20}\b(lecture|bài giảng)\b", re.IGNORECASE
)
TEXT = {
    "en": {
        "off": "The butler needs AI, which is off right now. Every page still works by hand.",
        "plan": "Here is my plan:\n{steps}\nReply in your own words: “ok”, “no”, or a change.",
        "skipped": "I left out: {why}.",
        "nothing": "I could not turn that into actions: {why}. Can you say it another way?",
        "running": "Doing it now. You can press Stop at any time.",
        "cancelled": "OK, nothing was changed.",
        "done": "Done: {done} of {total} steps.",
        "which": "Which one do you mean? {options}",
        "missions_left": "{n} missions left today: move one to tomorrow?",
        "deadline_risk": "“{title}” is at risk: plan more time?",
        "weak_before_exam": "“{topic}” is weak before {exam}: a cram drill?",
        "book_untouched": "You have not opened “{book}” for a week: study it today?",
    },
    "vi": {
        "off": "Trợ lý cần AI nhưng AI đang tắt. Mọi trang vẫn dùng được bằng tay.",
        "plan": "Kế hoạch của mình:\n{steps}\nBạn trả lời bằng lời của bạn: “ok”, “không”, hoặc "
        "điều cần đổi.",
        "skipped": "Mình bỏ qua: {why}.",
        "nothing": "Mình chưa biến được câu này thành việc cần làm: {why}. Bạn nói cách khác "
        "được không?",
        "running": "Mình làm ngay đây. Bạn có thể bấm Dừng bất cứ lúc nào.",
        "cancelled": "Được, mình không thay đổi gì.",
        "done": "Xong: {done} trên {total} bước.",
        "which": "Bạn muốn nói cái nào? {options}",
        "missions_left": "Còn {n} nhiệm vụ hôm nay: dời một cái sang mai nhé?",
        "deadline_risk": "“{title}” có nguy cơ trễ: thêm thời gian nhé?",
        "weak_before_exam": "“{topic}” còn yếu trước {exam}: ôn cấp tốc nhé?",
        "book_untouched": "Một tuần rồi bạn chưa mở “{book}”: học hôm nay nhé?",
    },
}


def _t(lang: str, key: str, **values: object) -> str:
    return TEXT.get(lang, TEXT["en"])[key].format(**values)


# --- Reading a command -------------------------------------------------------------------------


Proposed = tuple[str, dict]  # (catalogue name, args as JSON)


def _schedule_edit(db: Session, user: UserRow, text: str, now: datetime, lang: str):
    """Edits of existing tasks and missions. The AI reads the item from the student's own list
    first (ADR 0019: ids it invents are dropped); the rules are the fallback when it fails."""
    intent = chat_actions.read_schedule_edit(db, user, get_llm(), text, now, lang)
    if intent is None:  # no AI answer: the rules
        intent = chat_actions.detect_intent(text, now)
        if intent is not None and intent.op in chat_actions.SCHEDULE_EDIT_OPS:
            _resolve_by_rules(db, user, intent, now)
    if intent is None or intent.op not in chat_actions.SCHEDULE_EDIT_OPS:
        return None
    drafts, reason = chat_actions.drafts_from_intent(db, user, intent, now)
    if not drafts and intent.question:  # the AI's own question says best what is missing
        reason = intent.question
    return drafts, reason


def _resolve_by_rules(db: Session, user: UserRow, intent, now: datetime) -> None:
    """The task or session the rules' words name, when exactly one fits."""
    if intent.op in chat_actions.SESSION_OPS:
        rows = chat_actions.find_sessions(db, user, intent.target, now)
        if len(rows) == 1:
            intent.session_id, intent.task_id = rows[0].id, rows[0].task_id
        return
    from src.planner.service import list_tasks

    open_tasks = [t for t in list_tasks(db, user) if t.status != "done"]
    named = chat_actions.match_tasks(
        intent.target, open_tasks, chat_actions._course_codes(db, user)
    )
    if len(named) == 1:
        intent.task_id = named[0].id


def _from_draft(draft) -> Proposed:
    if draft.op == ChatActionOp.session_move:
        patch = draft.session_patch
        args = ButlerSessionMove(
            session_id=draft.session_id, on_date=patch.on_date, start=patch.start, end=patch.end
        )
        return "session.move", args.model_dump(mode="json")
    if draft.op == ChatActionOp.session_skip:
        return "session.skip", ButlerSessionRef(session_id=draft.session_id).model_dump(mode="json")
    edit = ButlerTaskEdit(task_id=draft.task_id, patch=draft.task_patch)
    return "task.edit", edit.model_dump(mode="json", exclude_unset=True)


def _page_book(db: Session, user: UserRow, page: str | None) -> BookRow | None:
    if page and (m := re.fullmatch(r"book:(\d+)", page)):
        book = db.get(BookRow, int(m[1]))
        if book is not None and book.deleted_at is None and allowed(db, user, book, "view"):
            return book
    return None


def _named_books(db: Session, user: UserRow, text: str) -> list[BookRow]:
    folded = _fold(text)
    books = db.scalars(
        select(BookRow).where(BookRow.id.in_(visible_book_ids(user)), BookRow.deleted_at.is_(None))
    ).all()
    return [b for b in books if len(b.name) >= 3 and _fold(b.name) in folded]


def read_command(
    db: Session, user: UserRow, text: str, page: str | None
) -> tuple[list[Proposed], list[str]]:
    """The actions a message asks for, and what could not be understood (A20 steps 1–3)."""
    from src.planner.service import has_task_details, local_now, parse_tasks

    now = local_now()
    lang = detect_language(text)
    found: list[Proposed] = []
    why: list[str] = []
    for piece in [p for p in _PIECES.split(text) if p and p.strip()]:
        if m := _BOOK.search(piece):
            page_book = _page_book(db, user, page)
            course = page_book.course_id if page_book else None
            body = BookCreate(name=m["name"].strip()[:120], course_id=course)
            found.append(("book.create", body.model_dump(mode="json")))
            continue
        if _LECTURE.search(piece):
            books = _named_books(db, user, piece) or [b for b in [_page_book(db, user, page)] if b]
            if not books:
                why.append("which Book the lecture is for")
                continue
            found.append(("lecture.start", LectureCreate(book_ids=[books[0].id]).model_dump()))
            continue
        if _REST.search(piece) and (day := quick_add._find_date(piece.lower(), now.date())):
            found.append(("rest_day.add", ButlerRestDay(on_date=day).model_dump(mode="json")))
            continue
        if chat_actions.detect_op(piece) == ChatActionOp.task_delete:
            from src.planner.service import list_tasks

            named = chat_actions.match_tasks(
                chat_actions.detect_intent(piece, now).target, list_tasks(db, user),
                chat_actions._course_codes(db, user),
            )  # fmt: skip
            if len(named) == 1:
                found.append(("task.delete", ButlerTaskRef(task_id=named[0].id).model_dump()))
            else:
                why.append("which task to delete")
            continue
        if chat_actions.is_plan_request(piece) and not has_task_details(piece):
            found.append(("plan.refresh", ButlerPlanRefresh().model_dump()))
            continue
        edit = _schedule_edit(db, user, piece, now, lang)
        if edit is not None:
            drafts, reason = edit
            if len(drafts) > 1:
                why.append("which: " + "; ".join(label for label, _ in drafts))
            elif drafts:
                found.append(_from_draft(drafts[0][1]))
            elif reason:
                why.append(reason)
            continue
        if has_task_details(piece):
            parsed = parse_tasks(db, user, piece, get_llm())
            if parsed.question:
                why.append(parsed.question)
            found += [("task.add", task.model_dump(mode="json")) for task in parsed.tasks]
    return found[:MAX_ACTIONS], why


def _reply_to_plan(text: str) -> ButlerConfirm:
    """The student's own-words reply to a plan: rules for a clear yes / no, AI for the rest."""
    if _YES.match(text):
        return ButlerConfirm(decision="yes")
    if _NO.match(text):
        return ButlerConfirm(decision="no")
    try:
        return get_llm().generate_json(
            load_prompt("butler_confirm"), f"<reply>{text}</reply>", ButlerConfirm
        )
    except LLMError:
        return ButlerConfirm(decision="change", change=text)


# --- Plans -------------------------------------------------------------------------------------


def _rows(db: Session, user: UserRow, plan_id: str) -> list[ButlerActionRow]:
    rows = list(
        db.scalars(
            select(ButlerActionRow)
            .where(ButlerActionRow.user_id == user.id, ButlerActionRow.plan_id == plan_id)
            .order_by(ButlerActionRow.position)
        )
    )
    if not rows:
        raise AppError("NOT_FOUND", "Plan not found", 404)
    return rows


def _pending(db: Session, user: UserRow, conversation_id: int) -> list[ButlerActionRow]:
    rows = db.scalars(
        select(ButlerActionRow)
        .where(
            ButlerActionRow.user_id == user.id,
            ButlerActionRow.conversation_id == conversation_id,
            ButlerActionRow.status == ButlerActionStatus.planned.value,
        )
        .order_by(ButlerActionRow.plan_id, ButlerActionRow.position)
    ).all()
    return list(rows)


def _conversation(db: Session, user: UserRow, body: ButlerMessage) -> ConversationRow:
    from src.chat.service import get_owned_conversation

    if body.conversation_id is not None:
        return get_owned_conversation(db, user, body.conversation_id)
    conv = ConversationRow(user_id=user.id, title=body.text.strip()[:60] or "Butler")
    db.add(conv)
    db.flush()
    return conv


def _plan(
    db: Session,
    user: UserRow,
    conv: ConversationRow,
    command: str,
    page: str | None,
    lang: str,
    given: list[Proposed] | None = None,
) -> ButlerReply:
    """Dry-run every action and describe the plan (A20 steps 3–4); nothing changes yet."""
    proposed, why = (given, []) if given else read_command(db, user, command, page)
    plan_id = uuid.uuid4().hex[:16]
    rows: list[ButlerActionRow] = []
    steps: list[str] = []
    for name, args in proposed:
        action = catalogue.get(name)
        parsed = action.args.model_validate(args)
        problem = action.dry_run(db, user, parsed)
        if problem:
            why.append(problem)
            continue
        steps.append(f"{len(steps) + 1}. {action.describe(db, parsed)}")
        rows.append(
            ButlerActionRow(
                user_id=user.id,
                conversation_id=conv.id,
                plan_id=plan_id,
                position=len(rows),
                action=name,
                args=args,
                result={"command": command, "page": page},
            )
        )
    if not rows:
        db.commit()
        reason = "; ".join(why) or "no action found"
        return ButlerReply(kind="clarify", text=_t(lang, "nothing", why=reason),
                           conversation_id=conv.id)  # fmt: skip
    db.add_all(rows)
    db.commit()
    text = _t(lang, "plan", steps="\n".join(steps))
    if why:
        text += "\n" + _t(lang, "skipped", why="; ".join(why))
    return ButlerReply(
        kind="plan",
        text=text,
        conversation_id=conv.id,
        plan_id=plan_id,
        actions=[ButlerAction.model_validate(r) for r in rows],
    )


def plan_in_chat(
    db: Session,
    user: UserRow,
    conversation_id: int,
    command: str,
    page: str | None = None,
    proposed: list[Proposed] | None = None,
) -> ButlerReply:
    """The chat's planner route hands commands here (v2 WP20): a plan in words, nothing changes
    before the student's own-words yes (replaces the chat's confirm cards and plan preview)."""
    conv = db.get(ConversationRow, conversation_id)
    lang = detect_language(command)
    if not ai_available(user):
        return ButlerReply(kind="off", text=_t(user.language or lang, "off"))
    return _plan(db, user, conv, command, page, lang, proposed)


def has_pending(db: Session, user: UserRow, conversation_id: int | None) -> bool:
    """Is a plan of this chat waiting for the student's reply?"""
    return conversation_id is not None and bool(_pending(db, user, conversation_id))


def message(db: Session, user: UserRow, body: ButlerMessage) -> ButlerReply:
    """One line typed in the butler box (A20)."""
    lang = detect_language(body.text)
    if not ai_available(user):
        return ButlerReply(kind="off", text=_t(user.language or lang, "off"))
    conv = _conversation(db, user, body)
    pending = _pending(db, user, conv.id)
    if pending:
        reply = _reply_to_plan(body.text)
        plan_id = pending[-1].plan_id
        rows = [r for r in pending if r.plan_id == plan_id]
        if reply.decision == "yes":
            for row in rows:
                row.status = ButlerActionStatus.confirmed.value
            db.commit()
            return ButlerReply(kind="running", text=_t(lang, "running"), conversation_id=conv.id,
                               plan_id=plan_id,
                               actions=[ButlerAction.model_validate(r) for r in rows])  # fmt: skip
        for row in pending:  # no, or a change: the old plan is dropped
            row.status = ButlerActionStatus.stopped.value
        db.commit()
        if reply.decision == "no":
            return ButlerReply(kind="cancelled", text=_t(lang, "cancelled"),
                               conversation_id=conv.id, plan_id=plan_id)  # fmt: skip
        command = f"{rows[0].result.get('command', '')} {reply.change or body.text}"
        return _plan(db, user, conv, command, rows[0].result.get("page"), lang)
    proposed, _ = read_command(db, user, body.text, body.page)
    if proposed:
        return _plan(db, user, conv, body.text, body.page, lang)
    return _answer(db, user, conv, body)


def _answer(db: Session, user: UserRow, conv: ConversationRow, body: ButlerMessage) -> ButlerReply:
    """A question: the chat answers it, from the student's Books first, with citations."""
    from src.chat.service import send_message

    response = send_message(
        db, user, ChatSend(conversation_id=conv.id, text=body.text, page_context=body.page)
    )
    return ButlerReply(kind="answer", text=response.text, conversation_id=conv.id,
                       response=response)  # fmt: skip


def step(db: Session, user: UserRow, plan_id: str) -> ButlerReply:
    """Run the next confirmed action through the page's own function (A20 step 6)."""
    rows = _rows(db, user, plan_id)
    lang = user.language or "en"
    nxt = next((r for r in rows if r.status == ButlerActionStatus.confirmed.value), None)
    if nxt is not None:
        action = catalogue.get(nxt.action)
        try:
            args = action.args.model_validate(nxt.args)
            problem = action.dry_run(db, user, args)
            if problem:
                raise AppError("VALIDATION_ERROR", problem, 422)
            result, undo, created = action.apply(db, user, args)
            nxt.status, nxt.applied_at = ButlerActionStatus.applied.value, utcnow()
            nxt.result = {**(nxt.result or {}), **result}
            nxt.undo, nxt.created_ids = undo, created
        except AppError as exc:
            db.rollback()
            nxt = db.get(ButlerActionRow, nxt.id)
            nxt.status = ButlerActionStatus.failed.value
            nxt.result = {**(nxt.result or {}), "error": exc.message}
        db.commit()
    rows = _rows(db, user, plan_id)
    running = any(r.status == ButlerActionStatus.confirmed.value for r in rows)
    done = sum(r.status == ButlerActionStatus.applied.value for r in rows)
    text = _t(lang, "running") if running else _t(lang, "done", done=done, total=len(rows))
    return ButlerReply(kind="running" if running else "done", text=text,
                       conversation_id=rows[0].conversation_id, plan_id=plan_id,
                       actions=[ButlerAction.model_validate(r) for r in rows])  # fmt: skip


def stop(db: Session, user: UserRow, plan_id: str) -> ButlerReply:
    """Stop before the next action (A20 step 7)."""
    rows = _rows(db, user, plan_id)
    for row in rows:
        if row.status in (ButlerActionStatus.confirmed.value, ButlerActionStatus.planned.value):
            row.status = ButlerActionStatus.stopped.value
    db.commit()
    return step(db, user, plan_id)


def undo(db: Session, user: UserRow, plan_id: str) -> ButlerReply:
    """Reverse the applied actions, last first, while the chat exists (A20 step 7)."""
    rows = _rows(db, user, plan_id)
    if rows[0].conversation_id is None:
        raise AppError("NOT_FOUND", "The chat of this plan has ended", 404)
    stop(db, user, plan_id)
    for row in reversed(_rows(db, user, plan_id)):
        if row.status != ButlerActionStatus.applied.value:
            continue
        try:
            catalogue.get(row.action).undo(db, user, row.undo or {}, row.created_ids or {})
            row = db.get(ButlerActionRow, row.id)
            row.status, row.undone_at = ButlerActionStatus.undone.value, utcnow()
        except AppError as exc:
            db.rollback()
            row = db.get(ButlerActionRow, row.id)
            row.result = {**(row.result or {}), "undo_error": exc.message}
        db.commit()
    return step(db, user, plan_id)


def history(db: Session, user: UserRow, conversation_id: int | None = None) -> list[ButlerAction]:
    """Every butler action, newest plan first (the visible action history)."""
    query = select(ButlerActionRow).where(ButlerActionRow.user_id == user.id)
    if conversation_id is not None:
        query = query.where(ButlerActionRow.conversation_id == conversation_id)
    rows = db.scalars(query.order_by(ButlerActionRow.id.desc())).all()
    return [ButlerAction.model_validate(r) for r in rows]


# --- Suggestions -------------------------------------------------------------------------------

LATE_HOUR = 18
UNTOUCHED_DAYS = 7
EXAM_SOON_DAYS = 7


def suggestions(db: Session, user: UserRow):
    """Small nudges at the right moments (Chat module "Suggestion triggers")."""
    from src.models.schemas import ButlerSuggestion, DeadlineState, SessionStatus, TaskType
    from src.models.tables import StudySessionRow, StudyTimeEventRow, TaskRow
    from src.planner.service import current_plan_row, local_now, plan_model
    from src.progress.mastery import weak_topics

    now = local_now()
    lang = user.language or "en"
    found: list[ButlerSuggestion] = []
    plan = current_plan_row(db, user)
    if plan is not None:
        left = db.scalars(
            select(StudySessionRow).where(
                StudySessionRow.plan_id == plan.id,
                StudySessionRow.on_date == now.date(),
                StudySessionRow.status == SessionStatus.planned.value,
            )
        ).all()
        if now.hour >= LATE_HOUR and len(left) >= 2:
            text = _t(lang, "missions_left", n=len(left))
            found.append(ButlerSuggestion(kind="missions_left", text=text))
        for risk in plan_model(db, plan).risks:
            if risk.state in (DeadlineState.tight, DeadlineState.impossible) and risk.task_id:
                text = _t(lang, "deadline_risk", title=risk.title)
                found.append(ButlerSuggestion(kind="deadline_risk", text=text,
                                              task_id=risk.task_id))  # fmt: skip
                break
    exams = db.scalars(
        select(TaskRow).where(
            TaskRow.user_id == user.id,
            TaskRow.type == TaskType.exam.value,
            TaskRow.status != "done",
            TaskRow.deadline > utcnow(),
            TaskRow.deadline <= utcnow() + timedelta(days=EXAM_SOON_DAYS),
        )
    ).all()
    for exam in exams:
        weak = weak_topics(db, user, exam.course_id)
        if weak:
            text = _t(lang, "weak_before_exam", topic=weak[0].title, exam=exam.title)
            found.append(ButlerSuggestion(kind="weak_before_exam", text=text, task_id=exam.id,
                                          asset_id=weak[0].asset_id))  # fmt: skip
            break
    since = now.date() - timedelta(days=UNTOUCHED_DAYS)
    for book in db.scalars(
        select(BookRow).where(
            BookRow.user_id == user.id, BookRow.schedule.is_(True), BookRow.deleted_at.is_(None)
        )
    ):
        touched = db.scalar(
            select(StudyTimeEventRow.id).where(
                StudyTimeEventRow.book_id == book.id, StudyTimeEventRow.on_date >= since
            )
        )
        if touched is None and book.created_at.date() < since:
            text = _t(lang, "book_untouched", book=book.name)
            found.append(ButlerSuggestion(kind="book_untouched", text=text, book_id=book.id))
            break
    return found
